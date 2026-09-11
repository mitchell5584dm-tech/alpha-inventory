import asyncio
from core.queries import generate_alerts, create_alerts_table


class AlertScheduler:
    def __init__(self, db, check_interval=300):
        self.db = db
        self.check_interval = check_interval
        self._task = None

    async def start(self):
        create_alerts_table(self.db)
        generate_alerts(self.db)
        self._task = asyncio.create_task(self._loop())
        print(f"Alert scheduler started ({self.check_interval}s interval)")

    async def _loop(self):
        while True:
            await asyncio.sleep(self.check_interval)
            try:
                generate_alerts(self.db)
            except Exception as e:
                print(f"Alert generation error: {e}")

    async def stop(self):
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            print("Alert scheduler stopped")
