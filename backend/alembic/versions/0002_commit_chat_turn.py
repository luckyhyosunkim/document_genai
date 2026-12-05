"""Provision chat users and commit complete chat turns atomically."""

from alembic import op

revision = "0002_commit_chat_turn"
down_revision = "0001_initial_schema"
branch_labels = None
depends_on = None

SIGNATURE = "public.commit_chat_turn(uuid, uuid, jsonb, jsonb, text, text)"


def upgrade() -> None:
    # A verified auth user needs an application row before creating its first thread.
    op.execute("""
        CREATE FUNCTION public.provision_chat_user() RETURNS trigger
        LANGUAGE plpgsql SECURITY DEFINER
        SET search_path = ''
        AS $$
        BEGIN
            INSERT INTO public.users (id) VALUES (NEW.id) ON CONFLICT (id) DO NOTHING;
            RETURN NEW;
        END;
        $$;
    """)
    op.execute("""
        REVOKE ALL ON FUNCTION public.provision_chat_user()
        FROM PUBLIC, anon, authenticated
    """)
    op.execute("""
        CREATE TRIGGER provision_chat_user_after_signup
        AFTER INSERT ON auth.users
        FOR EACH ROW EXECUTE FUNCTION public.provision_chat_user()
    """)
    op.execute("""
        INSERT INTO public.users (id)
        SELECT id FROM auth.users
        ON CONFLICT (id) DO NOTHING
    """)
    op.execute("""
        CREATE UNIQUE INDEX ix_chat_messages_user_message_id
        ON public.chat_messages (thread_id, (message_json->>'id'))
        WHERE role = 'user' AND message_json->>'id' IS NOT NULL
    """)
    op.execute("""
        CREATE FUNCTION public.commit_chat_turn(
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
            VALUES
                (p_thread_id, next_position, 'user', p_user_content, p_user_message),
                (p_thread_id, next_position + 1, 'assistant', p_assistant_content, p_assistant_message);

            UPDATE public.chat_threads SET updated_at = clock_timestamp() WHERE id = p_thread_id;
            RETURN p_assistant_message;
        END;
        $$;
    """)
    op.execute(f"REVOKE ALL ON FUNCTION {SIGNATURE} FROM PUBLIC, anon, authenticated")
    op.execute(f"GRANT EXECUTE ON FUNCTION {SIGNATURE} TO service_role")
    op.execute("NOTIFY pgrst, 'reload schema'")


def downgrade() -> None:
    op.execute(f"DROP FUNCTION {SIGNATURE}")
    op.execute("DROP INDEX public.ix_chat_messages_user_message_id")
    op.execute("DROP TRIGGER provision_chat_user_after_signup ON auth.users")
    op.execute("DROP FUNCTION public.provision_chat_user()")
    op.execute("NOTIFY pgrst, 'reload schema'")
