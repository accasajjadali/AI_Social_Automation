from app.cli import build_parser


def test_required_phase_two_commands_are_available():
    parser = build_parser()
    assert parser.parse_args(["validate"]).command == "validate"
    assert parser.parse_args(["setup-admin"]).command == "setup-admin"
    assert parser.parse_args(["workspace", "list"]).command == "workspace"
    assert parser.parse_args(["project", "list", "--workspace", "workspace"]).command == "project"
    assert parser.parse_args(["social-account", "list", "--workspace", "workspace"]).command == "social-account"
    assert parser.parse_args(["scan", "--workspace", "workspace", "--project", "project"]).command == "scan"
    assert parser.parse_args(["list-content", "--workspace", "workspace"]).command == "list-content"
    assert parser.parse_args(["show-content", "content-1"]).command == "show-content"
    assert parser.parse_args(["retry-failed", "content-1"]).command == "retry-failed"


def test_validate_has_no_auth_or_positional_arguments():
    parser = build_parser()
    assert parser.parse_args(["validate"]).command == "validate"


def test_account_commands_parse():
    parser = build_parser()
    assert parser.parse_args(["account", "add", "--workspace", "workspace", "--platform", "youtube", "--name", "Production", "--identifier", "production"]).command == "account"
    assert parser.parse_args(["account", "list", "--workspace", "workspace"]).command == "account"


def test_schedule_commands_parse():
    parser = build_parser()
    assert parser.parse_args(["schedule", "create-once", "--workspace", "workspace", "--project", "project", "--name", "Test", "--timezone", "America/Los_Angeles", "--at", "2026-07-27 21:30", "--job-type", "scheduled_publish_placeholder"]).command == "schedule"
    assert parser.parse_args(["scheduler", "run-once"]).command == "scheduler"
