"""Навигатор профбюро. Python 3.9+, только стандартная библиотека."""
import argparse
import secrets
import guide
import getpass
import json
import os
import re
import sys
import time
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

CONTACT = "Связаться с профбюро"
MENU = "Главное меню"
AID = "Материальная помощь"
GRANT = "Стипендии"
CONTACT_URL = "https://mai.ru/campus/360/join/profkom/contacts/"
HOME = [AID, GRANT, "Мои права", "Профсоюз", "Клубы и мероприятия", CONTACT, guide.FILES, guide.MIR]
AID_CHOICES = ["Матподдержка МАИ", "Помощь АПОС"]
GRANT_CHOICES = ["Академическая стипендия", "Социальная стипендия"]
SCHOLARSHIP = "https://mai.ru/education/studies/scholarship/"
CARDS = {
    "Мои права": ("Академические права и меры социальной поддержки перечислены в статье 34 Федерального закона № 273-ФЗ. Для разбора индивидуального случая воспользуйтесь кнопкой связи с профбюро.", "https://www.consultant.ru/document/cons_doc_LAW_140174/"),
    "Профсоюз": ("Профком обучающихся МАИ представляет интересы студентов. С вопросом о вступлении или поддержке обратитесь в профбюро своего института. О направлениях работы рассказывает страница профкома.", "https://mai.ru/campus/360/join/profkom/"),
    "Клубы и мероприятия": ("В каталоге МАИ выберите интересующее объединение и посмотрите описание его деятельности. Дату ближайшего набора или мероприятия уточните у организаторов.", "https://mai.ru/campus/360/join/"),
    CONTACT: ("На странице контактов МАИ найдите «Профбюро обучающихся института № 8». Обратитесь к представителю напрямую. Сообщения из этого чата автоматически не пересылаются.", CONTACT_URL),
}
RULES = {
    CONTACT: r"профбюро|связаться|контакт|специалист|человек|куда жаловаться",
    AID_CHOICES[1]: r"апос|остронуждающ",
    AID: r"матпомощ|материал\w*\s+(?:помощ|поддерж)|матподдерж|матпом",
    GRANT: r"стипенд|стипух",
    "Мои права": r"права|правами|право|отчисл|академотпуск",
    "Профсоюз": r"профсоюз|профком|профорг",
    "Клубы и мероприятия": r"клуб|кружок|мероприят|внеучеб|объединени",
}

def post(url, payload, headers=None, timeout=40):
    req = Request(url, json.dumps(payload).encode(), {"Content-Type": "application/json", **(headers or {})})
    with urlopen(req, timeout=timeout) as response:
        return json.load(response)

def model_topic(question):
    # Передаём только разрешённые тематические слова, без идентификаторов и свободного текста.
    vocabulary = set("деньги выплата выплаты финансовая поддержка нуждаюсь сессия оценки бюджет первый курс льгота льготы танцы спорт творчество вступить членство профсоюзная защита нарушение жалоба консультация представитель".split())
    terms = [w for w in re.findall(r"[а-яё]+", question) if w in vocabulary][:25]
    key = os.getenv("DEEPSEEK_API_KEY")
    if not key or not terms:
        return None
    try:
        result = post("https://api.deepseek.com/chat/completions", {
            "model": os.getenv("DEEPSEEK_MODEL", "deepseek-flash"),
            "messages": [{"role":"system","content":"Выбери одно название темы или верни «Неясно». Темы: " + ", ".join(HOME[:6])},
                         {"role":"user","content":" ".join(terms)}],
            "max_tokens":60, "stream":False
        }, {"Authorization":"Bearer " + key}, timeout=8)
        label = result["choices"][0]["message"]["content"].strip()
        return label if label in HOME else None
    except (OSError, ValueError, KeyError, TypeError, IndexError):
        return None

def legacy_reply(text):
    question = text.strip().casefold().replace("ё", "е")
    if question in ("/start", "/help", "/menu", MENU.casefold(), "привет"):
        return ("Навигатор профбюро · Институт № 8 МАИ\n\nВыберите тему или напишите вопрос своими словами. Для расчёта выберите «Стипендии», для получения бланков — «Документы». Не отправляйте в чат личные документы. Для личной консультации откройте контакты профбюро.", HOME)
    labels = HOME + AID_CHOICES + GRANT_CHOICES
    topic = next((name for name in labels if question == name.casefold()), None)
    if not topic:
        topic = next((name for name, pattern in RULES.items() if re.search(pattern, question)), None)
    if not topic:
        topic = model_topic(question)
    if topic in guide.PAGES:
        return guide.PAGES[topic]
    if topic in CARDS:
        answer, url = CARDS[topic]
        return f"{topic}\n\n{answer}\n\nИсточник: {url}", [CONTACT, MENU]
    return "По этому вопросу в справочнике пока нет точного ответа. Выберите тему или обратитесь в профбюро Института № 8.\n" + CONTACT_URL, HOME

def respond(text, context=None):
    if not text.strip():
        return 'Я читаю только текст и кнопки. Не отправляйте документы и реквизиты.', HOME, None, None
    if text in HOME or text.startswith('/'):
        context=None
    result = guide.lookup(text,context)
    if result:
        return result
    body, buttons = legacy_reply(text)
    return body, buttons, None, None


def reply(text):
    return respond(text)[:2]


def send_document(base, chat_id, filename):
    # Файл выбирается только по закрытому списку, не из сообщения.
    if filename not in guide.DOCS.values():
        raise ValueError('Недопустимый файл')
    raw=(guide.DIR / filename).read_bytes()
    mime = ('application/pdf' if filename.endswith('.pdf') else
            'application/vnd.openxmlformats-officedocument.wordprocessingml.document')
    boundary=secrets.token_hex(18)
    prefix=(f'--{boundary}\r\nContent-Disposition: form-data; name="chat_id"\r\n\r\n'
            f'{chat_id}\r\n--{boundary}\r\nContent-Disposition: form-data; '
            f'name="document"; filename="{filename}"\r\nContent-Type: {mime}\r\n\r\n')
    data=prefix.encode()+raw+f'\r\n--{boundary}--\r\n'.encode()
    request=Request(base+'sendDocument',data,{'Content-Type':'multipart/form-data; boundary='+boundary})
    with urlopen(request,timeout=60) as response:
        if not json.load(response).get('ok'):
            raise OSError('Telegram не принял файл')


def deliver(base, msg, sessions):
    cid=msg['chat']['id']
    now=time.monotonic()
    for uid in list(sessions):
        if sessions[uid][1] <= now:
            del sessions[uid]
    context=sessions.get(cid,(None,))[0]
    body,buttons,filename,current=respond(msg.get('text',''),context)
    keyboard=[]
    for label in buttons:
        if keyboard and len(keyboard[-1])==1 and max(len(label),len(keyboard[-1][0]))<=22:
            keyboard[-1].append(label)
        else:
            keyboard.append([label])
    payload={'chat_id':cid,'text':body,'link_preview_options':{'is_disabled':True},
             'reply_markup':{'keyboard':keyboard,'resize_keyboard':True}}
    post(base+'sendMessage',payload)
    # Храним только шаг выбора стипендии, без баллов и анкет.
    if current in (GRANT,guide.FIRST,guide.EXAMS):
        sessions[cid]=(current,now+600)
    else:
        sessions.pop(cid,None)
    if filename:
        try:
            send_document(base,cid,filename)
        except (OSError,ValueError):
            payload['text']='Не удалось отправить файл. Выберите его повторно в разделе «Документы» или обратитесь в профбюро.'
            post(base+'sendMessage',payload)


def serve(token):
    sessions={}
    base = "https://api.telegram.org/bot" + token + "/"
    offset = 0
    print("Бот запущен. Для остановки нажмите Ctrl+C.", flush=True)
    while True:
        try:
            updates = post(base+"getUpdates", {"offset":offset,"timeout":25,"allowed_updates":["message"]})["result"]
            for update in updates:
                msg = update.get("message", {})
                if msg.get("chat", {}).get("type") == "private":
                    try:
                        deliver(base,msg,sessions)
                    except HTTPError as exc:
                        if exc.code not in (400,403):
                            raise
                offset = update["update_id"] + 1
        except HTTPError as exc:
            if exc.code in (401,404,409):
                sys.exit("Проверьте токен, отсутствие webhook и других запущенных копий бота.")
            delay = 5
            if exc.code == 429:
                delay = int(json.load(exc).get("parameters",{}).get("retry_after",5))
            print(f"Telegram HTTP {exc.code}. Повтор через {delay} с.", flush=True)
            time.sleep(delay)
        except (URLError, TimeoutError, ConnectionError):
            print("Нет связи с Telegram. Повтор через 5 с.", flush=True)
            time.sleep(5)

def read_token():
    raw = os.getenv("TELEGRAM_BOT_TOKEN")
    while True:
        if raw is None:
            try:
                raw = getpass.getpass("Вставьте токен от @BotFather и нажмите Enter (ввод скрыт): ")
            except (EOFError, KeyboardInterrupt):
                sys.exit("Запуск отменён.")
        token = raw.strip().strip("\x60'\"").strip()
        if re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token):
            return token
        if not token or token == "\x16":
            print("Поле пустое или вставка не сработала. Попробуйте щёлкнуть правой кнопкой в окне для вставки.")
        else:
            print("Скопируйте только строку токена: цифры, двоеточие и код после него, без имени бота и текста сообщения.")
        raw = None

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--demo", action="store_true")
    args = parser.parse_args()
    if args.demo:
        print(reply("/start")[0], "\nМеню:", " · ".join(HOME))
        context=None
        while True:
            try:
                line = input("> ")
            except EOFError:
                break
            if line == "/exit":
                break
            answer, buttons, filename, context = respond(line,context)
            if filename:
                print("Файл:", guide.DIR / filename)
            print(answer, "\nМеню:", " · ".join(buttons))
    else:
        serve(read_token())

