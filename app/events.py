"""Шина подій для Server-Sent Events.

Кожен відкритий сеанс у браузері тримає одну чергу. Коли хтось займає,
відпускає чи викуповує місце, зміна лягає в черги всіх, хто дивиться на
цю ж схему залу — і схема оновлюється без перезавантаження.
"""

import json
import queue
import threading

QUEUE_SIZE = 128


class EventBus:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._topics: dict[str, set[queue.Queue]] = {}

    def subscribe(self, topic: str) -> queue.Queue:
        channel: queue.Queue = queue.Queue(maxsize=QUEUE_SIZE)
        with self._lock:
            self._topics.setdefault(topic, set()).add(channel)
        return channel

    def unsubscribe(self, topic: str, channel: queue.Queue) -> None:
        with self._lock:
            subscribers = self._topics.get(topic)
            if not subscribers:
                return
            subscribers.discard(channel)
            if not subscribers:
                self._topics.pop(topic, None)

    def publish(self, topic: str, payload: dict) -> None:
        message = json.dumps(payload, ensure_ascii=False)
        with self._lock:
            subscribers = list(self._topics.get(topic, ()))
        for channel in subscribers:
            try:
                channel.put_nowait(message)
            except queue.Full:
                # Клієнт не встигає читати: просимо його перезавантажити стан
                # цілком, замість того щоб накопичувати застарілі дельти.
                _drain(channel)
                try:
                    channel.put_nowait(json.dumps({"type": "resync"}))
                except queue.Full:
                    pass

    def listeners(self, topic: str) -> int:
        with self._lock:
            return len(self._topics.get(topic, ()))


def _drain(channel: queue.Queue) -> None:
    try:
        while True:
            channel.get_nowait()
    except queue.Empty:
        pass


bus = EventBus()


def showtime_topic(showtime_id: int) -> str:
    return f"showtime:{showtime_id}"


def publish_seats(showtime_id: int, changes: list[dict]) -> None:
    """changes: [{'seat': 12, 'state': 'held'|'free'|'sold', 'by': '<hash>'}]"""
    if not changes:
        return
    bus.publish(showtime_topic(showtime_id), {"type": "seats", "changes": changes})
