"""CONNECT-only dependency transport on a private, per-execution Docker network."""
import ipaddress
import select
import socket
import socketserver
import time

ALLOWED = frozenset({
    'registry.npmjs.org', 'dl.google.com', 'maven.google.com',
    'repo.maven.apache.org', 'repo1.maven.org',
    'repo.reactnative.dev',
    'plugins.gradle.org', 'plugins-artifacts.gradle.org',
})


def dependency_address(authority):
    host, separator, port = authority.rpartition(':')
    if not separator or port != '443' or host not in ALLOWED:
        raise ValueError('Dependency destination denied')
    addresses = socket.getaddrinfo(host, 443, family=socket.AF_INET, type=socket.SOCK_STREAM)
    if not addresses or any(not ipaddress.ip_address(item[4][0]).is_global for item in addresses):
        raise ValueError('Non-public dependency address denied')
    return addresses[0][4]


class Connection(socketserver.BaseRequestHandler):
    def handle(self):
        self.request.settimeout(30)
        with self.request.makefile('rb') as stream:
            line = stream.readline(4097)
            try:
                method, authority, protocol = line.decode('ascii').strip().split(' ')
                if len(line) > 4096 or method != 'CONNECT' or protocol != 'HTTP/1.1':
                    raise ValueError('CONNECT required')
                total = 0
                while True:
                    header = stream.readline(4097)
                    total += len(header)
                    if not header or total > 16384:
                        raise ValueError('Invalid proxy headers')
                    if header == b'\r\n':
                        break
                address = dependency_address(authority)
            except (ValueError, UnicodeError, OSError):
                self.request.sendall(b'HTTP/1.1 403 Forbidden\r\nConnection: close\r\n\r\n')
                return
            try:
                with socket.create_connection(address, timeout=30) as upstream:
                    self.request.sendall(b'HTTP/1.1 200 Connection Established\r\n\r\n')
                    deadline = time.monotonic() + 600
                    sockets = (self.request, upstream)
                    while time.monotonic() < deadline:
                        readable, _, _ = select.select(sockets, [], [], 30)
                        if not readable:
                            return
                        for source in readable:
                            data = source.recv(65536)
                            if not data:
                                return
                            (upstream if source is self.request else self.request).sendall(data)
            except OSError:
                return


class Proxy(socketserver.ThreadingTCPServer):
    allow_reuse_address = True
    daemon_threads = True
    request_queue_size = 64


if __name__ == '__main__':
    with Proxy(('0.0.0.0', 8080), Connection) as server:
        server.serve_forever()
