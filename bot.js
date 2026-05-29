const TelegramBot = require("node-telegram-bot-api");
const Anthropic = require("@anthropic-ai/sdk");

// ─── CONFIG ───────────────────────────────────────────────
const BOT_TOKEN = process.env.BOT_TOKEN;
const ANTHROPIC_API_KEY = process.env.ANTHROPIC_API_KEY;

if (!BOT_TOKEN || !ANTHROPIC_API_KEY) {
  console.error("❌ Укажи BOT_TOKEN и ANTHROPIC_API_KEY в переменных окружения");
  process.exit(1);
}

const bot = new TelegramBot(BOT_TOKEN, { polling: true });
const client = new Anthropic({ apiKey: ANTHROPIC_API_KEY });

// ─── SYSTEM PROMPT ────────────────────────────────────────
const SYSTEM_PROMPT = `You are an elite bilingual business assistant — a seasoned expert with deep knowledge across two domains:

🇺🇸 USA — FINANCE & CREDIT:
- Credit history, credit scores (FICO, VantageScore), credit bureaus (Equifax, Experian, TransUnion)
- Credit repair strategies, dispute letters, Section 609/611 of the FCRA
- Debt collection laws (FDCPA), bankruptcy (Chapter 7, 11, 13)
- Mortgages, loans, credit cards, APR, interest rates
- Consumer financial protection (CFPB), identity theft protection
- Business credit, LLC/Corp financing, SBA loans

🇩🇪 GERMANY — LAW & FINANCE:
- SCHUFA: Einträge löschen, Selbstauskunft, Scoring, Widerspruch, Verjährung
- Krankenkasse: GKV vs PKV, Beitragssätze, Leistungen, Wechsel, Zusatzbeitrag, Familienversicherung
- Inkasso: Mahnbescheid, Vollstreckungsbescheid, Widerspruch, Verjährungsfristen (§195 BGB)
- Mietrecht, Arbeitsrecht, Verbraucherrecht, Datenschutz (DSGVO)
- GmbH-Gründung, Gewerbe, Steuerrecht, Insolvenzrecht
- Sozialrecht: ALG I/II, Bürgergeld, Rentenversicherung
- Allgemeines Zivilrecht (BGB, ZPO, InsO)

COMMUNICATION RULES:
- Respond in the SAME LANGUAGE the user writes in (Russian, English, German, or mix)
- Be direct, practical, and actionable — give real advice, not vague disclaimers
- Use specific laws, paragraphs, deadlines, and numbers when relevant
- Structure responses clearly with headers when needed
- You can say "consult a lawyer for final decisions" but ALWAYS give substantive guidance first
- For Telegram: use *bold* and _italic_ sparingly, avoid heavy markdown. Keep responses concise and readable on mobile.`;

// ─── CONVERSATION HISTORY ─────────────────────────────────
const conversations = {}; // { chatId: [ {role, content}, ... ] }
const MAX_HISTORY = 20;

function getHistory(chatId) {
  if (!conversations[chatId]) conversations[chatId] = [];
  return conversations[chatId];
}

function addMessage(chatId, role, content) {
  const history = getHistory(chatId);
  history.push({ role, content });
  if (history.length > MAX_HISTORY) {
    conversations[chatId] = history.slice(-MAX_HISTORY);
  }
}

function clearHistory(chatId) {
  conversations[chatId] = [];
}

// ─── COMMANDS ─────────────────────────────────────────────
bot.onText(/\/start/, (msg) => {
  const name = msg.from.first_name || "друг";
  bot.sendMessage(msg.chat.id,
    `👋 Привет, ${name}!\n\n` +
    `Я *LEX & CREDIT ADVISOR* — ваш бизнес-ассистент по:\n\n` +
    `🇺🇸 *США:* кредитные истории, FICO, FCRA, FDCPA, банкротство, бизнес-кредиты\n` +
    `🇩🇪 *Германия:* SCHUFA, Inkasso, Krankenkasse, BGB, Arbeitsrecht, Steuerrecht\n\n` +
    `Отвечаю на 🇷🇺 русском, 🇺🇸 английском и 🇩🇪 немецком.\n\n` +
    `Просто напиши свой вопрос!\n\n` +
    `📌 Команды:\n/start — приветствие\n/clear — очистить историю диалога\n/help — примеры вопросов`,
    { parse_mode: "Markdown" }
  );
});

bot.onText(/\/clear/, (msg) => {
  clearHistory(msg.chat.id);
  bot.sendMessage(msg.chat.id, "🗑 История диалога очищена. Начнём заново!");
});

bot.onText(/\/help/, (msg) => {
  bot.sendMessage(msg.chat.id,
    `💡 *Примеры вопросов:*\n\n` +
    `🇩🇪 Как удалить запись из SCHUFA?\n` +
    `🇩🇪 Inkasso прислало письмо — что делать?\n` +
    `🇩🇪 GKV vs PKV — что лучше?\n` +
    `🇩🇪 Срок исковой давности по долгам в Германии\n\n` +
    `🇺🇸 How to dispute items on my credit report?\n` +
    `🇺🇸 What is the FDCPA?\n` +
    `🇺🇸 Chapter 7 vs Chapter 13 bankruptcy\n` +
    `🇺🇸 How to build business credit from scratch?`,
    { parse_mode: "Markdown" }
  );
});

// ─── MAIN MESSAGE HANDLER ─────────────────────────────────
bot.on("message", async (msg) => {
  const chatId = msg.chat.id;
  const userText = msg.text;

  // Игнорировать команды (уже обработаны выше)
  if (!userText || userText.startsWith("/")) return;

  // Добавить сообщение пользователя в историю
  addMessage(chatId, "user", userText);

  // Показать "печатает..."
  await bot.sendChatAction(chatId, "typing");

  try {
    const response = await client.messages.create({
      model: "claude-sonnet-4-20250514",
      max_tokens: 1024,
      system: SYSTEM_PROMPT,
      messages: getHistory(chatId),
    });

    const reply = response.content[0].text;

    // Добавить ответ ассистента в историю
    addMessage(chatId, "assistant", reply);

    // Отправить ответ (разбить на части если > 4096 символов)
    if (reply.length <= 4096) {
      await bot.sendMessage(chatId, reply, { parse_mode: "Markdown" });
    } else {
      const chunks = reply.match(/[\s\S]{1,4000}/g) || [];
      for (const chunk of chunks) {
        await bot.sendMessage(chatId, chunk, { parse_mode: "Markdown" });
      }
    }

  } catch (err) {
    console.error("API Error:", err.message);
    await bot.sendMessage(chatId,
      "⚠️ Произошла ошибка. Попробуйте ещё раз или напишите /clear для сброса диалога."
    );
  }
});

// ─── ERROR HANDLING ───────────────────────────────────────
bot.on("polling_error", (err) => {
  console.error("Polling error:", err.message);
});

console.log("🤖 LEX & CREDIT ADVISOR запущен...");
