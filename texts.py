"""User-facing texts in Russian and English. Edit wording here without touching logic."""
from config import cfg

T = {
    "ru": {
        "btn_ask": "💬 Спросить ассистента",
        "btn_report": "📄 Разбор отчёта",
        "btn_score": "📈 Мой скор",
        "btn_plan": "🗺 Мой план",
        "btn_ready": "✅ Готов ли я к кредиту?",
        "btn_digest_off": "🔕 Отключить сводки",
        "digest_off_done": "Еженедельные сводки отключены. Включить снова: /digest",
        "digest_on_done": "Еженедельные сводки включены: буду присылать их по понедельникам.",
        "ready_no_data": "Для проверки нужен отчёт или хотя бы ваш скор. Загрузите отчёт в «📄 Разбор отчёта» или добавьте скор в «📈 Мой скор».",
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
            "💳 Первые {trial} дней — всё бесплатно, затем {monthly}/мес. Связь со специалистом — всегда бесплатно.\n\n"
            "⚠️ Никогда не присылайте мне SSN, полные номера карт и счетов или пароли.\n"
            "Я даю образовательную информацию, это не юридическая и не финансовая консультация."
        ),
        "menu": "Главное меню. Задайте вопрос текстом или выберите раздел.",
        "no_access": (
            "Ваш бесплатный период закончился. ИИ-ассистент, разбор отчётов, план и напоминания доступны по подписке "
            "({monthly}/мес или {yearly}/год).\n\nСвязаться со специалистом можно бесплатно."
        ),
        "limit_msgs": "Вы достигли дневного лимита сообщений ({n}). Лимит обновится завтра.",
        "limit_reports": "Лимит разборов на этот месяц исчерпан (до {n} в месяц). Новый разбор будет доступен в следующем месяце.",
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
        "btn_ready": "✅ Am I ready for credit?",
        "btn_digest_off": "🔕 Turn off digests",
        "digest_off_done": "Weekly digests are off. To turn them back on: /digest",
        "digest_on_done": "Weekly digests are on: I'll send them on Mondays.",
        "ready_no_data": "The check needs a report or at least your score. Upload a report in \"📄 Report review\" or add your score in \"📈 My score\".",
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
            "💳 The first {trial} days are completely free, then {monthly}/month. Talking to a specialist is always free.\n\n"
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


T["ru"].update({
    "report_intro": ("Пришлите кредитный отчёт PDF-файлом или скриншоты (Credit Karma, Experian, приложение банка) — я разберу.\n\n"
                     "Файл остаётся в Telegram. Специалисту компании он передаётся только с вашего согласия, когда вы оставляете заявку."),
    "terms_prompt": ("Перед началом — коротко об условиях:\n"
                     "• я ИИ-ассистент и даю образовательную информацию, а не юридическую или финансовую консультацию;\n"
                     "• я не гарантирую удаление записей из отчёта или рост скора;\n"
                     "• ваши данные используются только для работы ассистента и связи со специалистом; отчёт передаётся специалисту только с вашего согласия;\n"
                     "• для ответов используется сервис OpenAI;\n"
                     "• через {trial} дней — подписка {monthly}/мес, её можно отменить в любой момент.\n\n"
                     "{terms_link}Нажимая «Принимаю», вы соглашаетесь с условиями использования и политикой конфиденциальности."),
    "terms_link": "Полный текст: {url}\n\n",
    "terms_link_cmd": "Полный текст: /terms\n\n",
    "btn_accept": "✅ Принимаю",
    "need_terms": "Чтобы продолжить, примите условия использования.",
    "terms_full": ("Условия использования (кратко)\n\n"
                   "1. Сервис: ИИ-ассистент {company} помогает разобраться в кредитной истории США. Информация носит образовательный характер.\n"
                   "2. Ассистент не является кредитной ремонтной услугой, юристом или финансовым консультантом и не гарантирует результат.\n"
                   "3. Подписка: {trial} дней бесплатно, затем {monthly}/мес или {yearly}/год. Отмена — в любой момент через «💳 Подписка»; доступ сохраняется до конца оплаченного периода.\n"
                   "4. Услуги специалистов компании оформляются отдельным письменным договором.\n"
                   "5. Данные: имя и username Telegram, ответы в анкете, телефон (если оставите), итоги разбора отчёта, история сообщений. "
                   "Файлы отчётов остаются в Telegram и передаются специалисту только с вашего согласия. Данные не продаются; для ответов используется OpenAI. Удалить данные: напишите специалисту.\n"
                   "6. Не отправляйте SSN, полные номера счетов и пароли.\n{contact}"),
    "qa_intro": "Давайте за минуту оценим вашу ситуацию — 5 вопросов, отвечайте кнопками. Отчёт пока не нужен.",
    "qa_q_score": "1/5. Какой у вас примерно кредитный скор?",
    "qa_opts_score": ["до 580", "580–669", "670–739", "740+", "Не знаю"],
    "qa_q_util": "2/5. Какая часть лимитов по кредиткам сейчас занята (сумма балансов / сумма лимитов)?",
    "qa_opts_util": ["до 10%", "10–30%", "30–50%", "больше 50%", "Не знаю"],
    "qa_q_late": "3/5. Были ли просрочки платежей за последние 2 года?",
    "qa_q_coll": "4/5. Есть ли долги в коллекторах (collections) или списанные счета (charge-off)?",
    "qa_opts_yn": ["Да", "Нет", "Не знаю"],
    "qa_q_goal": "5/5. Какая у вас цель?",
    "qa_estimate": "Это быстрая оценка по вашим ответам. Точный разбор — по отчёту.",
    "btn_quick": "⚡ Быстрая оценка",
    "btn_fw": "🧮 Посчитать, сколько погасить",
    "btn_upload_report": "📄 Загрузить отчёт для точного разбора",
    "fw_ask": "Напишите баланс и лимит самой загруженной карты через «/», например: 1200/2000",
    "fw_bad": "Формат: баланс/лимит, например 1200/2000",
    "fw_ok_low": "Загрузка {now:.0f}% — уже отлично. Главное — продолжайте гасить до даты выписки.",
    "fw_result": ("Сейчас загрузка этой карты {now:.0f}%.\n\n"
                  "Погасите ${pay:,.0f} до даты выписки (statement date, не due date) — в отчёт попадёт ${target:,.0f}, это {after:.0f}% лимита.\n"
                  "Если сразу не получается — первая цель ${pay30:,.0f}, чтобы опуститься ниже 30%.\n\n"
                  "Хотите, напомню за 3 дня до выписки?"),
    "btn_set_reminder": "⏰ Поставить напоминание",
    "shots_got": "Получил скриншотов: {n}. Пришлите ещё (до 8) или нажмите «Разобрать».",
    "btn_shots_go": "🔍 Разобрать",
    "ready_no_data_quick": "Для проверки нужен отчёт или скор. Самый быстрый путь — оценка за минуту:",
})
T["ru"].update({
    "au_offer": ("💳 Ещё один способ укрепить кредитную историю — программа {company}: мы можем добавить вас "
                 "дополнительным пользователем (authorized user) на наши кредитные карты с длинной положительной историей.\n\n"
                 "Как это работает и подходит ли это вам, расскажет специалист. Эффект зависит от модели скоринга и кредитора."),
    "btn_au": "💳 Узнать о программе",
    "au_problem": "Интересует программа authorized user (добавление на карты компании)",
})
T["ru"].update({
    "tri_serious": ("⚠️ В вашей кредитной истории есть записи, с которыми работают специалисты {company}:\n{items}\n\n"
                    "Именно они сильнее всего тянут скор вниз. Специалист бесплатно разберёт их с вами и расскажет, что можно сделать. "
                    "Решение о дальнейших шагах — за вами."),
    "btn_tri_serious": "👨‍💼 Разобрать со специалистом",
    "tri_problem": "Хочу разобрать негативные записи: {items}",
    "tri_improve": ("✅ Серьёзных негативных записей (коллекции, charge-off, просрочки) не видно.{reasons}\n"
                    "Значит, скор можно поднимать грамотным использованием кредита — следуйте рекомендациям выше, я буду помогать и напоминать.\n\n"
                    "Для дальнейшего роста {company} предлагает программу поддержки: мы можем добавить вас дополнительным пользователем "
                    "(authorized user) на наши карты с длинной положительной историей. Подробности и условия расскажет специалист; "
                    "эффект зависит от модели скоринга и кредитора."),
    "tri_reasons": " Скор сейчас сдерживают: {reasons}.",
    "tri_unknown": ("Пока непонятно, есть ли в истории негативные записи (коллекции, charge-off, просрочки) — от этого зависит, что делать дальше. "
                    "Загрузите отчёт или скриншоты: я проверю и подскажу следующий шаг."),
})
T["ru"].update({
    "lead_taken": "👨‍💼 Ваша заявка №{id} в работе: специалист {name} свяжется с вами в удобное время ({time}).",
    "btn_ref": "🎁 Пригласить друга",
    "ref_text": ("🎁 Пригласите друга по вашей ссылке:\n{link}\n\n"
                 "Когда друг оформит подписку, вы получите месяц бесплатно.\n\nПриглашено: {n} · оформили подписку: {paid}"),
    "ref_reward": "🎁 Ваш друг оформил подписку — дарим вам месяц бесплатно! {detail}",
    "del_confirm": ("Удалить все ваши данные? Будут удалены: история сообщений, разборы отчётов, скор, цель, напоминания и заявки. "
                    "Действие необратимо, бесплатный период повторно не предоставляется."),
    "btn_del_yes": "🗑 Да, удалить",
    "del_done": "Ваши данные удалены. Чтобы снова пользоваться ботом, нажмите /start.",
    "del_sub_first": "Сначала отмените подписку по карте, чтобы не было списаний, а потом повторите /delete_me.",
})
T["ru"].update({
    "share_ask": ("Передать специалисту ваш отчёт от {date} ({kind}), чтобы он сразу его посмотрел? "
                  "Его увидит только специалист, который возьмёт вашу заявку."),
    "btn_share_yes": "✅ Да, передать",
    "btn_share_no": "Нет",
    "kind_pdf": "PDF", "kind_photos": "скриншоты",
})
T["ru"].update({
    "btn_business": "💼 Бизнес-услуги",
    "biz_intro": ("💼 Бизнес-сопровождение {company}. Выберите, что вас интересует, и оставьте заявку — "
                  "специалист свяжется с вами и расскажет детали."),
    "biz_opts": ["🏢 Открытие компании в США",
                 "📋 Подготовка бизнес-кредитной истории к продуктам банков",
                 "📈 Развитие бизнес-скоринга и бизнес-кредитной истории",
                 "💳 Бизнес-займы, кредитные карты и кредитные линии"],
    "biz_problem": "Бизнес-услуга: {service}",
    "biz_note": "Банки обычно смотрят и на личную кредитную историю владельца — специалист подскажет, что подготовить.",
})
T["ru"].update({
    "limit_upsell_reports": "С подпиской — до {n} разборов в месяц: «💳 Подписка».",
    "limit_upsell_msgs": "С подпиской — до {n} сообщений в день: «💳 Подписка».",
})
T["en"].update({
    "limit_upsell_reports": "With a subscription you get up to {n} reviews a month: \"💳 Subscription\".",
    "limit_upsell_msgs": "With a subscription you get up to {n} messages a day: \"💳 Subscription\".",
})
T["en"].update({
    "btn_business": "💼 Business services",
    "biz_intro": ("💼 {company} business support. Choose what you're interested in and leave a request; "
                  "a specialist will contact you with the details."),
    "biz_opts": ["🏢 Forming a company in the US",
                 "📋 Preparing business credit for bank products",
                 "📈 Building business credit scores and history",
                 "💳 Business loans, credit cards and lines of credit"],
    "biz_problem": "Business service: {service}",
    "biz_note": "Banks usually also look at the owner's personal credit; the specialist will tell you what to prepare.",
})
T["en"].update({
    "share_ask": ("Share your report from {date} ({kind}) with the specialist so they can review it right away? "
                  "Only the specialist who takes your request will see it."),
    "btn_share_yes": "✅ Yes, share it",
    "btn_share_no": "No",
    "kind_pdf": "PDF", "kind_photos": "screenshots",
})
T["en"].update({
    "lead_taken": "👨‍💼 Your request #{id} is in progress: specialist {name} will contact you at a convenient time ({time}).",
    "btn_ref": "🎁 Invite a friend",
    "ref_text": ("🎁 Invite a friend with your link:\n{link}\n\n"
                 "When your friend subscribes, you get a month free.\n\nInvited: {n} · subscribed: {paid}"),
    "ref_reward": "🎁 Your friend subscribed, so you get a free month! {detail}",
    "del_confirm": ("Delete all your data? This removes your message history, report reviews, scores, goal, reminders and requests. "
                    "This can't be undone, and the free period isn't given again."),
    "btn_del_yes": "🗑 Yes, delete",
    "del_done": "Your data has been deleted. To use the bot again, tap /start.",
    "del_sub_first": "Please cancel your card subscription first so you aren't charged, then run /delete_me again.",
})
T["ru"].update({
    "inq_block": ("🔎 Hard inquiries за 2 года: {total}\n"
                  "• связаны с открытыми счетами (запрос в день открытия или чуть раньше): {linked}\n"
                  "• не связаны с открытыми счетами: {unlinked} ({by}){closed_note}\n\n"
                  "Несвязанные запросы специалист проверит: все ли из них вы действительно разрешали. "
                  "Решение по ним — после проверки."),
    "inq_closed_note": ", из них {n} — от счетов, которые уже закрыты",
    "btn_inq": "📋 Список запросов без открытого счёта",
    "btn_inq_send": "📤 Отправить специалистам на проверку",
    "inq_list_head": "📋 Запросы, не связанные с открытыми счетами: {n}\n(название - дата мм/дд/гг; «счёт закрыт» — запрос относится к уже закрытому счёту)",
    "inq_list_foot": ("Это кандидаты на проверку, а не готовое решение: если какой-то запрос вы не разрешали, специалист "
                      "разберёт его. Отправить этот список специалистам?"),
    "inq_none": "Запросов без открытого счёта не найдено. Загрузите свежий отчёт, если давно его не обновляли.",
    "inq_closed_mark": "счёт закрыт",
    "inq_problem": "Проверить hard inquiries, не связанные с открытыми счетами: {n} ({by})",
})
T["en"].update({
    "inq_block": ("🔎 Hard inquiries in the last 2 years: {total}\n"
                  "• linked to open accounts (inquiry on the opening day or shortly before): {linked}\n"
                  "• not linked to an open account: {unlinked} ({by}){closed_note}\n\n"
                  "A specialist will check whether you authorized each unlinked inquiry. Any decision comes after that check."),
    "inq_closed_note": "; {n} of them belong to accounts that are now closed",
    "btn_inq": "📋 Inquiries without an open account",
    "btn_inq_send": "📤 Send to specialists for review",
    "inq_list_head": "📋 Inquiries not linked to an open account: {n}\n(name - date mm/dd/yy; \"account closed\" means it belongs to a closed account)",
    "inq_list_foot": ("These are candidates for review, not a decision: if you didn't authorize an inquiry, a specialist "
                      "will handle it. Send this list to the specialists?"),
    "inq_none": "No inquiries without an open account were found. Upload a fresh report if yours is old.",
    "inq_closed_mark": "account closed",
    "inq_problem": "Review hard inquiries not linked to open accounts: {n} ({by})",
})
T["en"].update({
    "tri_serious": ("⚠️ Your credit history has items that {company} specialists work on:\n{items}\n\n"
                    "These are what pull your score down the most. A specialist will review them with you for free and explain the options. "
                    "The decision on next steps is yours."),
    "btn_tri_serious": "👨‍💼 Review with a specialist",
    "tri_problem": "I'd like to review negative items: {items}",
    "tri_improve": ("✅ No serious negative items (collections, charge-offs, late payments) found.{reasons}\n"
                    "So your score can grow through smarter credit use: follow the recommendations above, and I'll help and remind you.\n\n"
                    "For further growth, {company} offers a support program: we can add you as an authorized user on our cards with a long, "
                    "positive history. A specialist will explain the details and terms; the effect depends on the scoring model and the lender."),
    "tri_reasons": " What's holding your score back now: {reasons}.",
    "tri_unknown": ("It's not clear yet whether your history has negative items (collections, charge-offs, late payments), and that decides the next step. "
                    "Upload a report or screenshots and I'll check and suggest what to do."),
})
T["en"].update({
    "au_offer": ("💳 Another way to strengthen your credit history is the {company} program: we can add you "
                 "as an authorized user on our credit cards with a long, positive history.\n\n"
                 "A specialist will explain how it works and whether it fits you. The effect depends on the scoring model and the lender."),
    "btn_au": "💳 Learn about the program",
    "au_problem": "Interested in the authorized user program (being added to company cards)",
})
T["en"].update({
    "report_intro": ("Send your credit report as a PDF or screenshots (Credit Karma, Experian, your bank app) and I'll review it.\n\n"
                     "The file stays in Telegram. It's shared with a company specialist only with your consent, when you submit a request."),
    "terms_prompt": ("Before we start, the key terms:\n"
                     "• I'm an AI assistant providing educational information, not legal or financial advice;\n"
                     "• I don't guarantee removal of items or any score increase;\n"
                     "• your data is used only to run the assistant and connect you with a specialist; your report is shared with a specialist only with your consent;\n"
                     "• answers are generated with OpenAI;\n"
                     "• after {trial} days the subscription is {monthly}/month; cancel any time.\n\n"
                     "{terms_link}By tapping \"I agree\" you accept the Terms of Use and Privacy Policy."),
    "terms_link": "Full text: {url}\n\n",
    "terms_link_cmd": "Full text: /terms\n\n",
    "btn_accept": "✅ I agree",
    "need_terms": "Please accept the terms to continue.",
    "terms_full": ("Terms of Use (summary)\n\n"
                   "1. Service: the {company} AI assistant helps you understand US credit. Information is educational.\n"
                   "2. The assistant is not a credit repair service, lawyer or financial advisor and guarantees no results.\n"
                   "3. Subscription: {trial} days free, then {monthly}/month or {yearly}/year. Cancel any time under \"💳 Subscription\"; access lasts until the end of the paid period.\n"
                   "4. Services of the company's specialists require a separate written contract.\n"
                   "5. Data: Telegram name and username, questionnaire answers, phone (if provided), report review results, message history. "
                   "Report files stay in Telegram and are shared with a specialist only with your consent. Data is not sold; answers are generated with OpenAI. To delete your data, contact a specialist.\n"
                   "6. Do not send your SSN, full account numbers or passwords.\n{contact}"),
    "qa_intro": "Let's assess your situation in a minute: 5 questions, answer with buttons. No report needed yet.",
    "qa_q_score": "1/5. What's your approximate credit score?",
    "qa_opts_score": ["under 580", "580–669", "670–739", "740+", "Don't know"],
    "qa_q_util": "2/5. How much of your credit card limits is used now (total balances / total limits)?",
    "qa_opts_util": ["under 10%", "10–30%", "30–50%", "over 50%", "Don't know"],
    "qa_q_late": "3/5. Any late payments in the last 2 years?",
    "qa_q_coll": "4/5. Any collections or charged-off accounts?",
    "qa_opts_yn": ["Yes", "No", "Don't know"],
    "qa_q_goal": "5/5. What's your goal?",
    "qa_estimate": "This is a quick estimate from your answers. A report gives a precise review.",
    "btn_quick": "⚡ Quick assessment",
    "btn_fw": "🧮 Calculate how much to pay",
    "btn_upload_report": "📄 Upload a report for a precise review",
    "fw_ask": "Type the balance and limit of your most-used card with a \"/\", e.g.: 1200/2000",
    "fw_bad": "Format: balance/limit, e.g. 1200/2000",
    "fw_ok_low": "Utilization is {now:.0f}%, already excellent. Just keep paying before the statement date.",
    "fw_result": ("This card is at {now:.0f}% utilization.\n\n"
                  "Pay ${pay:,.0f} before the statement closing date (not the due date) and ${target:,.0f} will report, which is {after:.0f}% of the limit.\n"
                  "If that's too much right now, the first target is ${pay30:,.0f} to get under 30%.\n\n"
                  "Want a reminder 3 days before the statement?"),
    "btn_set_reminder": "⏰ Set a reminder",
    "shots_got": "Screenshots received: {n}. Send more (up to 8) or tap \"Review\".",
    "btn_shots_go": "🔍 Review",
    "ready_no_data_quick": "The check needs a report or a score. The fastest way is a one-minute assessment:",
})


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
