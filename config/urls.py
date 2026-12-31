from django.urls import include, path

from apps.accounts.views import profile, signup
from apps.analyst import views as analyst
from apps.anomalies import views as anomalies
from apps.dashboards import views as dashboards
from apps.datasets import demo
from apps.datasets import views as datasets
from apps.reports import views as reports

urlpatterns = [
    path("", demo.landing, name="home"),
    path("demo/", demo.demo, name="demo"),
    path("accounts/signup/", signup, name="signup"),
    path("accounts/profile/", profile, name="profile"),
    path("accounts/", include("django.contrib.auth.urls")),
    path("api/upload/", datasets.upload),
    path("api/data/<uuid:pk>/", datasets.detail),
    path("app/", analyst.home),
    path("api/<uuid:pk>/ask/", analyst.ask),
    path("api/<uuid:pk>/history/<int:cid>/", analyst.history),
    path("api/<uuid:pk>/boards/", dashboards.boards),
    path("api/<uuid:pk>/anomalies/", anomalies.anomalies),
    path("api/<uuid:pk>/export/<int:mid>/<str:fmt>/", reports.export),
    path("api/<uuid:pk>/reports/", reports.reports),
    path("api/<uuid:pk>/reports/<int:rid>/", reports.reports),
]
