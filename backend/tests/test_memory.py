import tempfile
from pathlib import Path

from backend.memory.conversation_store import ConversationStore


def test_conversation_persistence():
    with tempfile.TemporaryDirectory() as directory:
        store = ConversationStore(Path(directory) / "test.db")
        store.initialize()
        conversation_id = store.ensure_conversation(None)

        store.add_message(conversation_id, "user", "Hello")
        store.add_message(conversation_id, "assistant", "Hi")

        messages = store.get_messages(conversation_id)
        store.close()

    assert messages == [
        {"role": "user", "content": "Hello"},
        {"role": "assistant", "content": "Hi"},
    ]
