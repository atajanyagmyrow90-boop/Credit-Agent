"""User-facing texts in Russian and English. Edit wording here without touching logic."""
from config import cfg

T = {
    "ru": {
        "btn_ask": "💬 Спросить ассистента",
        "btn_report": "📄 Разбор отчёта",
        "btn_score": "📈 Мой скор",
        "btn_plan": "🗺 Мой план",
        "btn_goal": "🎯 Моя цель",
        "btn_remind": "⏰ Напоминания",
        "btn_specialist": "👨‍💼 Связаться со специалистом",
        "btn_sub": "💳 Подписка",
        "btn_lang": "🌐 Language",
        "choose_lang": "Выберите язык / Choose your language",
        "welcome": (
            "Здравствуйте! Я ИИ-ассистент {company} по кредитной истории в США.\n\n"
            "Что я умею:\n"
            "• разбираю ваш кредитный отчёт: hard inquiries, collections, негативные счета, загрузку карт;\n"
            "• объясняю, что и почему влияет на ваш скор, и считаю «что будет, если…»;\n"
            "• составляю личный план на 30/60/90 дней и напоминаю о датах выписки;\n"
            "• отслеживаю рост скора;\n"
            "• если ситуация требует профессиональной помощи — передаю вас специалисту.\n\n"
            "🎁 Первые {trial} дней — бесплатно, все функции.\n\n"
            "⚠️ Никогда не присылайте мне SSN, полные номера карт и счетов или пароли.\n"
            "Я даю образовательную информацию, это не юридическая и не финансовая консультация."
        ),
        "menu": "Главное меню. Задайте вопрос текстом или выберите раздел.",
        "no_access": (
            "Ваш бесплатный период закончился. ИИ-ассистент, разбор отчётов, план и напоминания доступны по подписке "
            "({monthly}/мес или {yearly}/год).\n\nСвязаться со специалистом можно бесплатно."
        ),
        "limit_msgs": "Вы достигли дневного лимита сообщений ({n}). Лимит обновится завтра.",
        "limit_reports": "В этом месяце вы уже загрузили {n} отчётов — это лимит. Новый разбор будет доступен в следующем месяце.",
        "thinking": "Думаю…",
        "ai_error": "Не получилось получить ответ. Попробуйте ещё раз через минуту.",
        "report_intro": (
            "Пришлите кредитный отчёт PDF-файлом — я разберу его.\n\n"
            "Файл не сохраняется: я храню только итоги разбора."
        ),
        "btn_no_report": "У меня нет отчёта",
        "how_get_report": (
            "Как получить отчёт:\n\n"
            "1️⃣ Бесплатно: annualcreditreport.com — официальный сайт, отчёты от Equifax, Experian и TransUnion. "
            "Скор там не показывается, но вся история есть. Скачайте PDF и пришлите мне.\n\n"
            "2️⃣ С баллами FICO от всех трёх бюро и мониторингом — через SmartCredit:\n{link}\n"
            "После оформления скачайте отчёт в PDF и пришлите сюда."
        ),
        "report_wait": "Читаю отчёт, это займёт до минуты…",
        "report_bad": "Не удалось прочитать файл. Пришлите, пожалуйста, текстовый PDF (не скан и не фото).",
        "report_not_pdf": "Мне нужен PDF-файл отчёта.",
        "report_header": "📄 Разбор кредитного отчёта",
        "score_ask": "Введите ваш текущий кредитный скор (число от 300 до 850):",
        "score_bad": "Нужно число от 300 до 850.",
        "score_saved": "Записал: {score}.",
        "score_hist": "📈 История вашего скора:\n{lines}\n\nИзменение с первой записи: {delta}",
        "score_empty": "Пока нет записей.",
        "btn_add_score": "➕ Добавить скор",
        "goal_ask": "Какая у вас цель?",
        "goal_opts": ["🏠 Ипотека", "🚗 Автокредит", "💳 Хорошая кредитка", "🏢 Аренда жилья", "📈 Просто поднять скор"],
        "goal_when": "Через сколько месяцев планируете? Напишите число (например, 6).",
        "goal_saved": "Цель сохранена: {goal}. Я буду учитывать её в советах и плане.",
        "remind_intro": (
            "Напоминания о дате выписки (statement date) помогают показать низкую загрузку карт в отчёте.\n"
            "За 3 дня до выписки я напомню погасить баланс.\n\nВаши напоминания:\n{list}"
        ),
        "remind_none": "— пока нет —",
        "btn_add_remind": "➕ Добавить карту",
        "btn_clear_remind": "🗑 Удалить все",
        "remind_ask": "Напишите название карты и день выписки через запятую, например: Chase Freedom, 15",
        "remind_bad": "Формат: Название карты, день (1–31).",
        "remind_saved": "Готово: напомню по карте {card} за 3 дня до {day}-го числа.",
        "remind_cleared": "Все напоминания удалены.",
        "remind_msg": "⏰ Через 3 дня дата выписки по карте {card}. Погасите баланс так, чтобы в выписку попало не больше 10% лимита — это поможет скору.",
        "plan_none": "Сначала загрузите отчёт («📄 Разбор отчёта») — план строится по нему.",
        "plan_header": "🗺 Ваш план",
        "lead_problem": "Опишите коротко, с чем нужна помощь специалиста:",
        "lead_phone": "Оставьте номер телефона для связи (кнопкой ниже или текстом):",
        "btn_share_phone": "📱 Отправить номер",
        "lead_time": "Когда вам удобно поговорить? (например: будни после 18:00 EST)",
        "lead_done": "Спасибо! Заявка №{id} передана специалисту — с вами свяжутся и обсудят детали.",
        "btn_contact_spec": "👨‍💼 Связаться со специалистом",
        "sub_status_trial": "🎁 Бесплатный период до {date}.",
        "sub_status_active": "✅ Подписка активна до {date} ({plan}).",
        "sub_status_none": "Подписки нет.",
        "sub_offer": "Тарифы:\n• {monthly} в месяц (карта, автопродление)\n• {yearly} в год (карта или Zelle)",
        "btn_pay_month": "💳 {monthly}/мес — картой",
        "btn_pay_year": "💳 {yearly}/год — картой",
        "btn_pay_zelle": "🏦 {yearly}/год — Zelle",
        "btn_manage": "⚙️ Управлять подпиской",
        "pay_link": "Оплата по защищённой ссылке Stripe:\n{url}\n\nПосле оплаты подписка включится автоматически.",
        "pay_unavailable": "Оплата картой временно недоступна. Попробуйте Zelle или напишите специалисту.",
        "zelle_info": (
            "Оплата через Zelle — {amount} за год.\n\n"
            "Получатель: <b>{recipient}</b>\n{name}\n"
            "В комментарии к переводу укажите: <code>{code}</code>\n\n"
            "После перевода нажмите кнопку ниже и пришлите имя отправителя и дату перевода (или скриншот)."
        ),
        "btn_zelle_sent": "✅ Я отправил(а) перевод",
        "zelle_ask_ref": "Пришлите имя отправителя в Zelle и дату перевода (или скриншот):",
        "zelle_pending": "Спасибо! Платёж передан на проверку. Как только специалист подтвердит получение, подписка продлится автоматически.",
        "zelle_ok": "✅ Платёж подтверждён. Подписка активна до {date}.",
        "zelle_rejected": "❌ Не удалось подтвердить платёж через Zelle. Свяжитесь со специалистом, если считаете это ошибкой.",
        "stripe_ok": "✅ Оплата получена. Подписка активна до {date}.",
        "trial_3d": "Через 3 дня заканчивается бесплатный период. Чтобы сохранить доступ к ассистенту, плану и напоминаниям, оформите подписку: «💳 Подписка».",
        "trial_end": "Бесплатный период закончился. Оформите подписку в разделе «💳 Подписка», чтобы продолжить.",
        "nudge_report": "Прошёл месяц с последнего разбора. Загрузите свежий отчёт — я покажу, что изменилось.",
        "cancel": "Отмена",
        "cancelled": "Отменено.",
        "plan_month": "месячная",
        "plan_year": "годовая",
        "lang_set": "Язык: русский 🇷🇺",
    },
    "en": {
        "btn_ask": "💬 Ask the assistant",
        "btn_report": "📄 Report review",
        "btn_score": "📈 My score",
        "btn_plan": "🗺 My plan",
        "btn_goal": "🎯 My goal",
        "btn_remind": "⏰ Reminders",
        "btn_specialist": "👨‍💼 Talk to a specialist",
        "btn_sub": "💳 Subscription",
        "btn_lang": "🌐 Язык",
        "choose_lang": "Выберите язык / Choose your language",
        "welcome": (
            "Hi! I'm the {company} AI assistant for US credit.\n\n"
            "What I do:\n"
            "• review your credit report: hard inquiries, collections, negative accounts, utilization;\n"
            "• explain what drives your score and calculate \"what if…\" scenarios;\n"
            "• build a personal 30/60/90-day plan and remind you about statement dates;\n"
            "• track your score over time;\n"
            "• connect you with a specialist when your situation needs professional help.\n\n"
            "🎁 The first {trial} days are free, all features included.\n\n"
            "⚠️ Never send me your SSN, full card or account numbers, or passwords.\n"
            "I provide educational information, not legal or financial advice."
        ),
        "menu": "Main menu. Type a question or pick a section.",
        "no_access": (
            "Your free period has ended. The AI assistant, report reviews, plan and reminders are available with a subscription "
            "({monthly}/month or {yearly}/year).\n\nTalking to a specialist is always free."
        ),
        "limit_msgs": "You've reached today's message limit ({n}). It resets tomorrow.",
        "limit_reports": "You've uploaded {n} reports this month, which is the limit. A new review will be available next month.",
        "thinking": "Thinking…",
        "ai_error": "Couldn't get an answer. Please try again in a minute.",
        "report_intro": "Send your credit report as a PDF and I'll review it.\n\nThe file isn't stored; I keep only the review results.",
        "btn_no_report": "I don't have a report",
        "how_get_report": (
            "How to get your report:\n\n"
            "1️⃣ Free: annualcreditreport.com, the official site for Equifax, Experian and TransUnion reports. "
            "No score, but the full history. Download the PDF and send it here.\n\n"
            "2️⃣ With FICO scores from all three bureaus and monitoring, via SmartCredit:\n{link}\n"
            "After signing up, download the report as a PDF and send it here."
        ),
        "report_wait": "Reading your report, this can take up to a minute…",
        "report_bad": "I couldn't read that file. Please send a text-based PDF (not a scan or photo).",
        "report_not_pdf": "I need the report as a PDF file.",
        "report_header": "📄 Credit report review",
        "score_ask": "Enter your current credit score (a number from 300 to 850):",
        "score_bad": "Please enter a number from 300 to 850.",
        "score_saved": "Saved: {score}.",
        "score_hist": "📈 Your score history:\n{lines}\n\nChange since first entry: {delta}",
        "score_empty": "No entries yet.",
        "btn_add_score": "➕ Add score",
        "goal_ask": "What's your goal?",
        "goal_opts": ["🏠 Mortgage", "🚗 Auto loan", "💳 Good credit card", "🏢 Renting a home", "📈 Just raise my score"],
        "goal_when": "In how many months? Type a number (e.g. 6).",
        "goal_saved": "Goal saved: {goal}. I'll take it into account in advice and your plan.",
        "remind_intro": (
            "Statement-date reminders help you report low utilization.\n"
            "I'll remind you 3 days before each statement to pay the balance down.\n\nYour reminders:\n{list}"
        ),
        "remind_none": "— none yet —",
        "btn_add_remind": "➕ Add a card",
        "btn_clear_remind": "🗑 Delete all",
        "remind_ask": "Type the card name and statement day separated by a comma, e.g.: Chase Freedom, 15",
        "remind_bad": "Format: Card name, day (1–31).",
        "remind_saved": "Done: I'll remind you about {card} 3 days before the {day}th.",
        "remind_cleared": "All reminders deleted.",
        "remind_msg": "⏰ Your {card} statement closes in 3 days. Pay it down so no more than 10% of the limit reports; it helps your score.",
        "plan_none": "Upload a report first (\"📄 Report review\"); the plan is built from it.",
        "plan_header": "🗺 Your plan",
        "lead_problem": "Briefly describe what you need a specialist's help with:",
        "lead_phone": "Leave a phone number to reach you (button below or type it):",
        "btn_share_phone": "📱 Share my number",
        "lead_time": "When is a good time to talk? (e.g. weekdays after 6 pm EST)",
        "lead_done": "Thank you! Request #{id} has been sent to a specialist, who will contact you to discuss the details.",
        "btn_contact_spec": "👨‍💼 Talk to a specialist",
        "sub_status_trial": "🎁 Free period until {date}.",
        "sub_status_active": "✅ Subscription active until {date} ({plan}).",
        "sub_status_none": "No active subscription.",
        "sub_offer": "Plans:\n• {monthly} per month (card, auto-renew)\n• {yearly} per year (card or Zelle)",
        "btn_pay_month": "💳 {monthly}/mo — card",
        "btn_pay_year": "💳 {yearly}/yr — card",
        "btn_pay_zelle": "🏦 {yearly}/yr — Zelle",
        "btn_manage": "⚙️ Manage subscription",
        "pay_link": "Pay via secure Stripe link:\n{url}\n\nYour subscription activates automatically after payment.",
        "pay_unavailable": "Card payment is temporarily unavailable. Try Zelle or contact a specialist.",
        "zelle_info": (
            "Pay with Zelle: {amount} per year.\n\n"
            "Recipient: <b>{recipient}</b>\n{name}\n"
            "Put this in the memo: <code>{code}</code>\n\n"
            "After sending, tap the button below and send the sender name and date (or a screenshot)."
        ),
        "btn_zelle_sent": "✅ I've sent the payment",
        "zelle_ask_ref": "Send the Zelle sender name and payment date (or a screenshot):",
        "zelle_pending": "Thanks! Your payment is being verified. Once a specialist confirms it, your subscription extends automatically.",
        "zelle_ok": "✅ Payment confirmed. Subscription active until {date}.",
        "zelle_rejected": "❌ We couldn't confirm your Zelle payment. Please contact a specialist if you think this is a mistake.",
        "stripe_ok": "✅ Payment received. Subscription active until {date}.",
        "trial_3d": "Your free period ends in 3 days. To keep the assistant, plan and reminders, subscribe under \"💳 Subscription\".",
        "trial_end": "Your free period has ended. Subscribe under \"💳 Subscription\" to continue.",
        "nudge_report": "It's been a month since your last review. Upload a fresh report and I'll show you what changed.",
        "cancel": "Cancel",
        "cancelled": "Cancelled.",
        "plan_month": "monthly",
        "plan_year": "yearly",
        "lang_set": "Language: English 🇺🇸",
    },
}


def t(lang: str, key: str, **kw) -> str:
    base = dict(
        company=cfg.company_name,
        trial=cfg.trial_days,
        monthly=cfg.price_monthly_label,
        yearly=cfg.price_yearly_label,
        link=cfg.smartcredit_link,
    )
    base.update(kw)
    value = T.get(lang, T["en"]).get(key, T["en"].get(key, key))
    return value.format(**base) if isinstance(value, str) else value


def all_variants(key: str) -> set[str]:
    return {T[lang][key].format(company="", trial="", monthly="", yearly="", link="") for lang in T}
