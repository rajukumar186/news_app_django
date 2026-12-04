import traceback
from asgiref.sync import sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer
from .rag_service import query_rag_assistant

ASSISTANT_EMAIL = "assistant@thepeoplesera.com"


class ChatConsumer(AsyncJsonWebsocketConsumer):

  async def connect(self):
    self.room_name = self.scope["url_route"]["kwargs"]["room_name"]
    self.room_group_name = f"chat_{self.room_name}"

    await self.channel_layer.group_add(self.room_group_name, self.channel_name)
    await self.accept()

  async def disconnect(self, close_code):
    try:
      await self.channel_layer.group_discard(
          self.room_group_name, self.channel_name
      )
    except Exception:
      pass

  async def receive_json(self, content):
    user_message = (content.get("message") or "").strip()
    sender_email = content.get("sender_email", "guest@thepeoplesera.com")

    if not user_message:
      return

    # 1. Echo user message
    await self.channel_layer.group_send(
        self.room_group_name,
        {
            "type": "chat_message",
            "sender_email": sender_email,
            "message": user_message,
        },
    )

    # 2. Show typing bubble while fetching RAG answer
    await self.channel_layer.group_send(
        self.room_group_name,
        {
            "type": "chat_typing",
            "sender_email": ASSISTANT_EMAIL,
            "typing": True,
            "label": "Fetching info...",
        },
    )

    # 3. Run RAG safely in thread pool, always clearing typing state
    try:
      ai_response = await sync_to_async(query_rag_assistant)(user_message)
    except Exception as e:
      traceback.print_exc()
      ai_response = f"⚠️ Sorry, an error occurred: {str(e)}"
    finally:
      await self.channel_layer.group_send(
          self.room_group_name,
          {
              "type": "chat_typing",
              "sender_email": ASSISTANT_EMAIL,
              "typing": False,
          },
      )

    # 4. Send final AI response
    await self.channel_layer.group_send(
        self.room_group_name,
        {
            "type": "chat_message",
            "sender_email": ASSISTANT_EMAIL,
            "message": ai_response,
        },
    )

  async def chat_typing(self, event):
    await self.send_json({
        "type": "typing",
        "sender_email": event["sender_email"],
        "typing": event["typing"],
        "label": event.get("label", ""),
    })

  async def chat_message(self, event):
    await self.send_json({
        "type": "message",
        "sender_email": event["sender_email"],
        "message": event["message"],
    })