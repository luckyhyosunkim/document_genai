"""Persist validated citations with their assistant messages."""

from alembic import op

revision = "0003_commit_chat_citations"
down_revision = "0002_commit_chat_turn"
branch_labels = None
depends_on = None


def _replace_function(*, with_citations: bool) -> None:
    insert_citations = (
        """
            INSERT INTO public.message_citations (message_id, chunk_id, position, quote)
            SELECT assistant_id,
                   (part->'data'->>'chunkId')::uuid,
                   (row_number() OVER (ORDER BY ordinal) - 1)::integer,
                   part->'data'->>'quote'
            FROM pg_catalog.jsonb_array_elements(p_assistant_message->'parts')
                 WITH ORDINALITY AS parts(part, ordinal)
            WHERE part->>'type' = 'data-citation';
    """
        if with_citations
        else ""
    )
    op.execute(f"""
        CREATE OR REPLACE FUNCTION public.commit_chat_turn(
            p_thread_id uuid,
            p_owner_id uuid,
            p_user_message jsonb,
            p_assistant_message jsonb,
            p_user_content text,
            p_assistant_content text
        ) RETURNS jsonb
        LANGUAGE plpgsql SECURITY INVOKER
        SET search_path = ''
        AS $$
        DECLARE
            thread_owner uuid;
            saved_position integer;
            saved_user jsonb;
            saved_reply jsonb;
            next_position integer;
            assistant_id uuid;
        BEGIN
            SELECT user_id INTO thread_owner
            FROM public.chat_threads WHERE id = p_thread_id FOR UPDATE;

            IF NOT FOUND THEN
                RAISE SQLSTATE 'PT404' USING MESSAGE = 'Thread not found';
            END IF;
            IF thread_owner IS DISTINCT FROM p_owner_id THEN
                RAISE SQLSTATE 'PT403' USING MESSAGE = 'Thread access denied';
            END IF;

            SELECT position, message_json INTO saved_position, saved_user
            FROM public.chat_messages
            WHERE thread_id = p_thread_id AND role = 'user'
              AND message_json->>'id' = p_user_message->>'id';

            IF FOUND THEN
                IF saved_user IS DISTINCT FROM p_user_message THEN
                    RAISE SQLSTATE 'PT409'
                        USING MESSAGE = 'Message ID already used for different content';
                END IF;
                SELECT message_json INTO saved_reply
                FROM public.chat_messages
                WHERE thread_id = p_thread_id AND role = 'assistant'
                  AND position = saved_position + 1;
                IF saved_reply IS NULL THEN
                    RAISE SQLSTATE 'PT500' USING MESSAGE = 'Saved reply is unavailable';
                END IF;
                RETURN saved_reply;
            END IF;

            SELECT COALESCE(MAX(position) + 1, 0) INTO next_position
            FROM public.chat_messages WHERE thread_id = p_thread_id;

            INSERT INTO public.chat_messages (thread_id, position, role, content, message_json)
            VALUES (p_thread_id, next_position, 'user', p_user_content, p_user_message);

            INSERT INTO public.chat_messages (thread_id, position, role, content, message_json)
            VALUES (p_thread_id, next_position + 1, 'assistant', p_assistant_content, p_assistant_message)
            RETURNING id INTO assistant_id;

            {insert_citations}

            UPDATE public.chat_threads SET updated_at = clock_timestamp() WHERE id = p_thread_id;
            RETURN p_assistant_message;
        END;
        $$;
    """)


def upgrade() -> None:
    _replace_function(with_citations=True)


def downgrade() -> None:
    _replace_function(with_citations=False)
