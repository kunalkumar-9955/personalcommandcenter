import django, os, base64, subprocess
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'config.settings')
django.setup()
from apps.github_integration.models import GitHubUserIntegration
gh = GitHubUserIntegration.objects.filter(is_active=True).first()
token = gh.get_access_token()
owner = gh.github_username
auth_bytes = f"{owner}:{token}".encode()
auth_header = f"AUTHORIZATION: basic {base64.b64encode(auth_bytes).decode()}"
push_cmd = [
    'git',
    '-c', f'http.extraheader={auth_header}',
    '-c', 'http.postBuffer=524288000',
    'push', '-u', 'origin', 'main'
]
res = subprocess.run(push_cmd, cwd=r'E:\DocReader\docfusion-reader', capture_output=True, text=True, timeout=120)
print('STATUS CODE:', res.returncode)
print('STDOUT:', res.stdout)
print('STDERR:', res.stderr)
