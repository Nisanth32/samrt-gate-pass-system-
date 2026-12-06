from django.core.management.base import BaseCommand, CommandError
from accounts.models import User


class Command(BaseCommand):
    help = 'Securely provision an initial HOD or Security account.'

    def add_arguments(self, parser):
        parser.add_argument('--email', required=True, help='Email address for the staff account.')
        parser.add_argument(
            '--role',
            required=True,
            choices=[User.Role.HOD, User.Role.SECURITY],
            help='Role to assign (HOD or SECURITY).',
        )
        parser.add_argument('--password', required=True, help='Initial strong password.')
        parser.add_argument('--staff', action='store_true', help='Grant Django admin access (is_staff=True).')

    def handle(self, *args, **options):
        email = options['email'].strip().lower()
        role = options['role']
        password = options['password']

        if User.objects.filter(email=email).exists():
            raise CommandError(f'A user with email {email} already exists.')

        user = User.objects.create_user(
            email=email,
            password=password,
            role=role,
            is_active=True,
            is_staff=options['staff'],
        )
        self.stdout.write(self.style.SUCCESS(f'Created {role} account: {user.email} (id={user.id})'))
