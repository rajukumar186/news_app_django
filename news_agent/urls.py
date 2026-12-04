from django.urls import path
from news_agent import views

app_name = "news_agent"

urlpatterns = [
    path("jobs/ingest/", views.ingest_video, name="ingest_video"),
    path("jobs/", views.list_jobs, name="list_jobs"),
    path("jobs/<int:job_id>/publish/", views.publish_job, name="publish_job"),
]