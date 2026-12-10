#!/usr/bin/env python3
"""Telegram-бот: квиз по контакторам постоянного тока. Только стандартная библиотека.

  BOT_TOKEN=123:abc python3 bot.py        # запуск
  python3 bot.py --check                  # проверка вопросов на лимиты Telegram
"""
import json, os, random, sys, time, urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(HERE, "questions.json"), encoding="utf-8") as f:
    QUESTIONS = json.load(f)
WEAK = {"1.3", "1.4", "1.7", "1.14"}  # слабые места из плана

HELP = ("Квиз по контакторам постоянного тока.\n\n"
        "/quiz — все вопросы вперемешку\n"
        "/weak — только слабые места (3, 4, 7, 14 из списка 1)\n"
        "/stop — остановить\n\n"
        "Главная идея: нет нуля тока → дуга не гаснет → магнитное дутьё и камера.")


def check():
    bad = 0
    for q in QUESTIONS:
        opts = [q["correct"]] + q["wrong"]
        if len(q["q"]) > 300 or len(q["why"]) > 200 or any(len(o) > 100 for o in opts) \
                or not 2 <= len(opts) <= 10 or len(set(opts)) != len(opts):
            print("ПРОБЛЕМА:", q["id"]); bad += 1
    print(f"{len(QUESTIONS)} вопросов, проблем: {bad}")
    return bad


def api(token, method, **params):
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{token}/{method}",
        data=json.dumps(params).encode(), headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)["result"]


class Quiz:
    def __init__(self, call):
        self.call = call          # call(method, **params)
        self.sessions = {}        # chat_id -> state
        self.polls = {}           # poll_id -> chat_id

    def start(self, chat, pool):
        qs = [q for q in QUESTIONS if q["id"] in pool] if pool else list(QUESTIONS)
        random.shuffle(qs)
        self.sessions[chat] = {"queue": qs, "total": len(qs), "score": 0, "missed": [], "cur": None}
        self.call("sendMessage", chat_id=chat, text=f"Поехали! Вопросов: {len(qs)}")
        self.next(chat)

    def next(self, chat):
        s = self.sessions[chat]
        if not s["queue"]:
            return self.finish(chat)
        q = s["queue"].pop(0)
        opts = [q["correct"]] + q["wrong"]
        random.shuffle(opts)
        n = s["total"] - len(s["queue"])
        res = self.call("sendPoll", chat_id=chat, question=f"[{n}/{s['total']}] {q['q']}",
                        options=opts, type="quiz", correct_option_id=opts.index(q["correct"]),
                        is_anonymous=False, explanation=q["why"])
        s["cur"] = (q, opts.index(q["correct"]))
        self.polls[res["poll"]["id"]] = chat

    def answer(self, poll_id, option_ids):
        chat = self.polls.pop(poll_id, None)
        s = self.sessions.get(chat)
        if not s or not s["cur"]:
            return
        q, ok = s["cur"]
        if option_ids and option_ids[0] == ok:
            s["score"] += 1
        else:
            s["missed"].append(q["id"])
        s["cur"] = None
        self.next(chat)

    def finish(self, chat):
        s = self.sessions.pop(chat)
        text = f"Готово: {s['score']} из {s['total']}."
        if s["missed"]:
            text += "\nПовтори вопросы: " + ", ".join(s["missed"]) + "\nЗапусти /quiz ещё раз."
        else:
            text += "\nБез ошибок!"
        self.call("sendMessage", chat_id=chat, text=text)

    def update(self, u):
        if "poll_answer" in u:
            pa = u["poll_answer"]
            return self.answer(pa["poll_id"], pa.get("option_ids", []))
        m = u.get("message") or {}
        cmd = (m.get("text") or "").split("@")[0].strip()
        chat = (m.get("chat") or {}).get("id")
        if cmd in ("/start", "/help"):
            self.call("sendMessage", chat_id=chat, text=HELP)
        elif cmd == "/quiz":
            self.start(chat, None)
        elif cmd == "/weak":
            self.start(chat, WEAK)
        elif cmd == "/stop":
            self.sessions.pop(chat, None)
            self.call("sendMessage", chat_id=chat, text="Остановлено. /quiz — начать заново.")


def main():
    if "--check" in sys.argv:
        sys.exit(1 if check() else 0)
    token = os.environ.get("BOT_TOKEN")
    if not token:
        sys.exit("Задай BOT_TOKEN (токен от @BotFather).")
    quiz = Quiz(lambda method, **p: api(token, method, **p))
    offset = None
    print("Бот запущен. Ctrl+C — выход.")
    while True:
        try:
            for u in api(token, "getUpdates", offset=offset, timeout=30,
                         allowed_updates=["message", "poll_answer"]):
                offset = u["update_id"] + 1
                quiz.update(u)
        except Exception as e:
            print("Ошибка:", e); time.sleep(3)


if __name__ == "__main__":
    main()
