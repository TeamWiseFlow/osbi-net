"""Drain dashboard streams before Uvicorn waits for HTTP requests to finish."""
import uvicorn


class ClientServer(uvicorn.Server):
    async def shutdown(self, sockets=None):
        # Lifespan shutdown runs after HTTP draining, too late to end SSE streams.
        self.config.app.state.shutdown_requested.set()
        await super().shutdown(sockets=sockets)


def serve(app, *, port):
    config = uvicorn.Config(app, host="127.0.0.1", port=port,
                            timeout_graceful_shutdown=10)
    server = ClientServer(config)
    try:
        server.run()
    except KeyboardInterrupt:
        pass
    if not server.started:
        raise SystemExit(3)
