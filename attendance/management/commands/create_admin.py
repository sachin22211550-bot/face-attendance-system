"""Create the default admin account:  python manage.py create_admin"""
from django.core.management.base import BaseCommand

from attendance.db import users
from attendance.services import create_user


class Command(BaseCommand):
    help = "Create the default admin account (username: admin, password: admin123) if missing."

    def add_arguments(self, parser):
        parser.add_argument("--username", default="admin")
        parser.add_argument("--password", default="admin123")
        parser.add_argument("--name", default="Administrator")

    def handle(self, *args, **opts):
        if users().find_one({"username": opts["username"]}):
            self.stdout.write(self.style.WARNING(f"User '{opts['username']}' already exists - nothing to do."))
            return
        create_user(opts["username"], opts["password"], role="admin", name=opts["name"])
        self.stdout.write(self.style.SUCCESS(
            f"Admin created -> username: {opts['username']}  password: {opts['password']}"))
        self.stdout.write(self.style.WARNING("Change this password after your first login!"))
