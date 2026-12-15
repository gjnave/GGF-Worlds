"""App-owned temporary HTTPS tunnel, using a separate loopback listener."""
import asyncio
import hashlib
import re
import secrets
import subprocess
from aiohttp import web

SHA256 = '2493dbc168923bb3e59e5e7716f71deced92992eea9acd6e9d74f84ac7751343'


class PublicAccess:
    def __init__(self, root):
        self.root = root
        self.site = self.process = self.reader = None
        self.port = 0
        self.host = self.key = ''
        self.lock = asyncio.Lock()

    @property
    def link(self):
        if self.host and self.process and self.process.returncode is None:
            return f'https://{self.host}/connect/{self.key}'
        return ''

    async def stop(self):
        self.host = self.key = ''
        if self.process and self.process.returncode is None:
            self.process.terminate()
            await self.process.wait()
        if self.reader:
            await self.reader
        if self.site:
            await self.site.stop()
        self.site = self.process = self.reader = None
        self.port = 0
        (self.root/'public-link.txt').write_text('Phone access disabled.\n', encoding='utf-8')

    async def start(self, runner):
        await self.stop()
        executable = self.root/'tools'/'cloudflared.exe'
        if not executable.exists() or hashlib.sha256(executable.read_bytes()).hexdigest() != SHA256:
            raise RuntimeError('Run INSTALL.bat to install the verified phone connector.')
        for port in range(8886,8916):
            site = web.TCPSite(runner, '127.0.0.1', port)
            try: await site.start()
            except OSError: continue
            self.port, self.site = port, site
            break
        else: raise RuntimeError('No free phone port')
        self.key = secrets.token_urlsafe(32)
        try:
            self.process = await asyncio.create_subprocess_exec(str(executable), 'tunnel',
                '--no-autoupdate', '--url', f'http://127.0.0.1:{self.port}',
                stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT,
                creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            found = asyncio.Event()
            async def read_log():
                with (self.root/'public-tunnel.log').open('a',encoding='utf-8') as log:
                    while raw := await self.process.stdout.readline():
                        line = raw.decode(errors='replace')
                        log.write(line)
                        log.flush()
                        match = re.search(r'https://([a-z0-9-]+\.trycloudflare\.com)',line)
                        if match:
                            self.host = match[1]
                            found.set()
            self.reader = asyncio.create_task(read_log())
            await asyncio.wait_for(found.wait(),45)
            (self.root/'public-link.txt').write_text(self.link+'\n',encoding='utf-8')
        except BaseException:
            await self.stop()
            raise
