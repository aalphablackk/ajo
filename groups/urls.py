from django.urls import path
from . import views

app_name = "groups"

urlpatterns = [
    path("create/", views.create_group, name="create_group"),
    path("my-groups/", views.my_groups, name="my_groups"),
    path("<int:group_id>/", views.group_workspace, name="group_workspace"),
    path("<int:group_id>/cycles/",views.cycle_overview,name="cycle_overview"),
    path("<int:group_id>/cycles/create/",views.create_cycle,name="create_cycle"),
    path("<int:group_id>/edit/",views.edit_group,name="edit_group"),
    path("invite/<uuid:token>/",views.invitation_detail,name="invitation_detail"),
    path("<int:group_id>/toggle-invitation/",views.toggle_invitation,name="toggle_invitation"),
    path("<int:group_id>/publish/",views.publish_group,name="publish_group"),
    path("<int:group_id>/close/",views.close_group,name="close_group"),
    path("<int:group_id>/reopen/",views.reopen_group,name="reopen_group"),
    path("<int:group_id>/delete/",views.delete_group,name="delete_group"),
    path("invite/<uuid:token>/request/",views.request_to_join,name="request_to_join"),
    path("<int:group_id>/members/",views.manage_members,name="manage_members"),
    path("<int:group_id>/members/<int:membership_id>/approve/",views.approve_member,name="approve_member"),
    path("<int:group_id>/members/<int:membership_id>/reject/",views.reject_member,name="reject_member"),
    path("<int:group_id>/members/<int:membership_id>/remove/",views.remove_member,name="remove_member"),
    path("<int:group_id>/members/<int:membership_id>/readd/",views.readd_member,name="readd_member"),
    path("<int:group_id>/cycles/<int:cycle_id>/rotation/",views.manage_rotation,name="manage_rotation"),
    path("<int:group_id>/cycles/<int:cycle_id>/rotation/random/",views.generate_random_rotation,name="generate_random_rotation"),
    path("<int:group_id>/cycles/<int:cycle_id>/rotation/confirm/",views.confirm_rotation,name="confirm_rotation"),
    path("<int:group_id>/cycles/<int:cycle_id>/activate/",views.activate_cycle,name="activate_cycle",),
    path("notifications/",views.notification_list,name="notification_list",),
    path("notifications/<int:notification_id>/read/",views.mark_notification_read,name="mark_notification_read",),
    path("notifications/read-all/",views.mark_all_notifications_read,name="mark_all_notifications_read",),
    path("<int:group_id>/contributions/submit/",views.contribution_submit,name="contribution_submit",),
    path("<int:group_id>/contributions/",views.contribution_management,name="contribution_management",),
    path("<int:group_id>/contributions/<int:submission_id>/verify/",views.verify_contribution,name="verify_contribution",),
    path("<int:group_id>/contributions/<int:submission_id>/reject/",views.reject_contribution,name="reject_contribution",),
    path("<int:group_id>/contributions/<int:submission_id>/evidence/",views.download_contribution_evidence,name="download_contribution_evidence",),
]