"""Shared bounded HTTP header reader; no panel or target imports."""
import http.client


class HeaderReader:
    def __init__(self, stream):
        self.stream, self.remaining = stream, 16384
    def readline(self, size=-1):
        data = self.stream.readline(min(8193, size) if size >= 0 else 8193)
        self.remaining -= len(data)
        if self.remaining < 0 or len(data) > 8192:
            raise http.client.LineTooLong('header')
        return data
