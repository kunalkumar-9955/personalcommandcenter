"""
WebSocket consumer for real-time dashboard updates.
Sends project status changes to connected clients automatically.
"""

import json
import logging
from channels.generic.websocket import AsyncWebsocketConsumer

logger = logging.getLogger(__name__)


class DashboardConsumer(AsyncWebsocketConsumer):
    """
    WebSocket consumer that pushes real-time project updates
    to the dashboard without requiring a page refresh.
    """

    GROUP_NAME = "dashboard_updates"

    async def connect(self):
        await self.channel_layer.group_add(self.GROUP_NAME, self.channel_name)
        await self.accept()
        logger.info(f"WebSocket client connected: {self.channel_name}")

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard(self.GROUP_NAME, self.channel_name)
        logger.info(f"WebSocket client disconnected: {self.channel_name}")

    async def receive(self, text_data=None, bytes_data=None):
        """Handle incoming messages from client (e.g., ping)."""
        if text_data:
            data = json.loads(text_data)
            if data.get("type") == "ping":
                await self.send(text_data=json.dumps({"type": "pong"}))

    # ---- Group message handlers ----

    async def project_updated(self, event):
        """Send project update to WebSocket client."""
        await self.send(
            text_data=json.dumps(
                {
                    "type": "project_updated",
                    "project": event["project"],
                }
            )
        )

    async def stats_updated(self, event):
        """Send updated dashboard stats to WebSocket client."""
        await self.send(
            text_data=json.dumps(
                {
                    "type": "stats_updated",
                    "stats": event["stats"],
                }
            )
        )

    async def sync_event(self, event):
        """Send sync activity event to WebSocket client."""
        await self.send(
            text_data=json.dumps(
                {
                    "type": "sync_event",
                    "event": event["data"],
                }
            )
        )
