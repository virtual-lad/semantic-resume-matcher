from django.views.generic import DetailView, ListView

from .models import Job


class JobListView(ListView):
    model = Job
    template_name = "jobs/list.html"
    context_object_name = "jobs"
    paginate_by = 20


class JobDetailView(DetailView):
    model = Job
    template_name = "jobs/detail.html"
    context_object_name = "job"
