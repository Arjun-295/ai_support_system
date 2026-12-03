from opensearchpy import OpenSearch


class OpenSearchClient:
    def __init__(self, host: str, port: int, *, use_ssl: bool = False):
        protocol = "https" if use_ssl else "http"
        self.client = OpenSearch(
            hosts=[{"host": host, "port": port, "scheme": protocol}],
            use_ssl=use_ssl,
            verify_certs=use_ssl,
            ssl_show_warn=use_ssl,
        )

    def ping(self) -> bool:
        return bool(self.client.ping())
