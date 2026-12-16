"""Runs inside Unsloth's own Python, not Helo's. Loads one installed model and answers requests.

Reads one JSON request per line from stdin and writes one JSON answer per line.
Never prints any part of a letter: errors are reported by type only.
"""

import base64
import json
import os
import sys


def main() -> None:
    model, context = sys.argv[1], int(sys.argv[2])
    answers = os.fdopen(os.dup(1), "w", encoding="utf-8")
    os.dup2(2, 1)  # anything libraries print goes to stderr, which Helo throws away

    def send(message: dict) -> None:
        answers.write(json.dumps(message) + "\n")
        answers.flush()

    try:
        from unsloth_cli._inference import configure_quiet_logging, load_chat_backend

        configure_quiet_logging()
        chat = load_chat_backend(model, hf_token=None, max_seq_length=context, load_in_4bit=True)
        backend = chat._backend
    except BaseException as e:  # Unsloth leaves with SystemExit when a load is refused
        send({"error": f"Unsloth could not load the model ({type(e).__name__})."})
        return
    send({"ready": True})
    for line in sys.stdin:
        request = json.loads(line)
        try:
            text, stats, content, picture = "", {}, request["prompt"], {}
            if request.get("picture"):
                with open(request["picture"], "rb") as f:
                    picture = {"images": [base64.b64encode(f.read()).decode()], "image_ordinal": 0}
                content = [{"type": "image"}, {"type": "text", "text": content}]
            for chunk in backend.generate_chat_response(
                messages=[{"role": "user", "content": content}], system_prompt=request["instructions"],
                temperature=0.0, top_p=1.0, top_k=0, max_new_tokens=request["max_tokens"], enable_thinking=False,
                response_format={"type": "json_schema", "json_schema": {"name": "answer", "strict": True, "schema": request["schema"]}},
                stats_holder=stats, **picture,
            ):
                if isinstance(chunk, str):
                    text = chunk  # each chunk repeats the answer so far
            send({"text": str(text)})
        except Exception as e:
            send({"error": f"Unsloth could not answer ({type(e).__name__})."})
    chat.close()


if __name__ == "__main__":  # Unsloth starts its own child process, which imports this file again
    main()
