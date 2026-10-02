from marketlens.db.session import create_engine, create_session_factory

URL = "postgresql+asyncpg://user:secret@localhost:5432/marketlens"


def test_create_engine_uses_asyncpg_and_does_not_connect() -> None:
    # Nothing listens on this URL's port; building the engine must not open a connection.
    engine = create_engine("postgresql+asyncpg://user:secret@127.0.0.1:1/nope")

    assert engine.dialect.driver == "asyncpg"


def test_session_factory_keeps_objects_readable_after_commit() -> None:
    factory = create_session_factory(create_engine(URL))

    session = factory()

    assert session.sync_session.expire_on_commit is False
