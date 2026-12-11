"""Add a teacher/admin:  python manage.py create_user priya --name "Prof. Priya" --role teacher"""
from getpass import getpass

from django.core.management.base import BaseCommand, CommandError

from attendance.services import create_user


class Command(BaseCommand):
    help = "Create a teacher or admin user."

    def add_arguments(self, parser):
        parser.add_argument("username")
        parser.add_argument("--name", default="")
        parser.add_argument("--role", choices=["admin", "teacher"], default="teacher")
        parser.add_argument("--password", default=None, help="Omit to be prompted securely.")

    def handle(self, *args, **opts):
        password = opts["password"] or getpass("Password: ")
        if len(password) < 6:
            raise CommandError("Password must be at least 6 characters.")
        try:
            create_user(opts["username"], password, opts["role"], opts["name"])
        except ValueError as exc:
            raise CommandError(str(exc))
        self.stdout.write(self.style.SUCCESS(f"Created {opts['role']} '{opts['username']}'."))
