from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import StudentProfile

User = get_user_model()

DEFAULT_PASSWORD = "devpass123"

SEED_USERS = [
    {
        "email": "moderator@comfor.dev",
        "role": User.Role.MODERATOR,
        "profile": {"rollno": "22UCS100", "year": 5, "programme": StudentProfile.Programme.BTECH_CSE},
    },
    {
        "email": "student1@comfor.dev",
        "role": User.Role.STUDENT,
        "profile": {"rollno": "23UCS101", "year": 4, "programme": StudentProfile.Programme.BTECH_CSE},
    },
    {
        "email": "student2@comfor.dev",
        "role": User.Role.STUDENT,
        "profile": {"rollno": "24UEC102", "year": 3, "programme": StudentProfile.Programme.BTECH_ECE},
    },
    {
        "email": "student3@comfor.dev",
        "role": User.Role.STUDENT,
        "profile": {"rollno": "25UCC103", "year": 2, "programme": StudentProfile.Programme.BTECH_CCE},
    },
    {
        "email": "noprofile@comfor.dev",
        "role": User.Role.STUDENT,
        "profile": None,
    },
]


class Command(BaseCommand):
    help = "Create development test users with profiles. Existing users are left unchanged."

    def add_arguments(self, parser):
        parser.add_argument("--password", default=DEFAULT_PASSWORD,
            help="password for newly created users")

    @transaction.atomic
    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("seed_dev only runs with DEBUG=True.")

        for spec in SEED_USERS:
            user, created = User.objects.get_or_create(
                email=spec["email"],                
                defaults={"role": spec["role"], "username": spec["email"].split("@")[0]},
            )
            if created:
                user.set_password(options["password"])
                user.save()
            if spec["profile"] and not hasattr(user, "profile"):
                StudentProfile.objects.create(user=user, **spec["profile"])

            status = "created" if created else "exists"
            self.stdout.write(f"{status:8} {user.email} ({user.role})")

        self.stdout.write(self.style.SUCCESS("Seeding done."))