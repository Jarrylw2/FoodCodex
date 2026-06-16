import os
from dotenv import load_dotenv
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    CallbackQueryHandler,
    filters,
    ContextTypes,
)
from supabase import create_client, Client
from datetime import datetime, timezone, timedelta

load_dotenv()

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_KEY = os.getenv("SUPABASE_KEY")
ALLOWED_USERS = os.getenv("ALLOWED_USERS", "")

allowed_user_ids = [
    int(user_id.strip())
    for user_id in ALLOWED_USERS.split(",")
    if user_id.strip()
]

supabase: Client = create_client(SUPABASE_URL, SUPABASE_KEY)


def is_allowed(user_id: int) -> bool:
    return user_id in allowed_user_ids

#log food
async def log_food(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user

    if not is_allowed(telegram_user.id):
        await update.message.reply_text("Sorry, this bot is private.")
        return

    food_name = " ".join(context.args).strip()

    if not food_name:
        await update.message.reply_text(
            "Usage:\n/log food name\n\nExample:\n/log chicken breast"
        )
        return

    context.user_data["pending_log_food_name"] = food_name

    await update.message.reply_text(
        f"Logging: {food_name}\n\n"
        "Reply with macros in this format:\n"
        "calories protein carbs fats\n\n"
        "Example:\n250 45 0 8"
    )

async def handle_macro_reply(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user

    if not is_allowed(telegram_user.id):
        await update.message.reply_text("Sorry, this bot is private.")
        return

    pending_log_food_name = context.user_data.get("pending_log_food_name")
    pending_save_food_name = context.user_data.get("pending_save_food_name")

    if not pending_log_food_name and not pending_save_food_name:
        return

    text = update.message.text.strip()
    parts = text.split()

    if len(parts) != 4:
        await update.message.reply_text(
            "Please reply with exactly 4 numbers:\n"
            "calories protein carbs fats\n\n"
            "Example:\n250 45 0 8"
        )
        return

    try:
        calories = float(parts[0])
        protein = float(parts[1])
        carbs = float(parts[2])
        fats = float(parts[3])
    except ValueError:
        await update.message.reply_text(
            "All macros must be numbers.\n\n"
            "Example:\n250 45 0 8"
        )
        return

    user_result = supabase.table("users").select("id").eq(
        "telegram_id", telegram_user.id
    ).execute()

    if not user_result.data:
        await update.message.reply_text("Please run /start first.")
        return

    user_id = user_result.data[0]["id"]

    if pending_log_food_name:
        food_name = pending_log_food_name

        supabase.table("food_logs").insert({
            "user_id": user_id,
            "food_name": food_name,
            "calories": calories,
            "protein": protein,
            "carbs": carbs,
            "fats": fats,
        }).execute()

        context.user_data.pop("pending_log_food_name", None)

        await update.message.reply_text(
            f"Logged: {food_name}\n"
            f"{calories:.0f} kcal | P {protein:g}g | C {carbs:g}g | F {fats:g}g"
        )
        return

    if pending_save_food_name:
        food_name = pending_save_food_name

        supabase.table("saved_foods").insert({
            "user_id": user_id,
            "food_name": food_name,
            "calories": calories,
            "protein": protein,
            "carbs": carbs,
            "fats": fats,
        }).execute()

        context.user_data.pop("pending_save_food_name", None)

        await update.message.reply_text(
            f"Saved food: {food_name}\n"
            f"{calories:.0f} kcal | P {protein:g}g | C {carbs:g}g | F {fats:g}g"
        )
        return

def progress_bar(current, goal, length=10):
    if goal <= 0:
        return "□" * length + " 0%"

    percent = current / goal
    filled = round(min(percent, 1) * length)
    empty = length - filled

    return "■" * filled + "□" * empty + f" {percent * 100:.0f}%"

# /today - return today's count
async def today(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user

    if not is_allowed(telegram_user.id):
        await update.message.reply_text("Sorry, this bot is private.")
        return

    user_result = supabase.table("users").select("id").eq(
        "telegram_id", telegram_user.id
    ).execute()

    if not user_result.data:
        await update.message.reply_text("Please run /start first.")
        return

    user_id = user_result.data[0]["id"]

    # Singapore timezone UTC+8
    sg_tz = timezone(timedelta(hours=8))
    now_sg = datetime.now(sg_tz)

    start_of_day_sg = now_sg.replace(hour=0, minute=0, second=0, microsecond=0)
    start_of_next_day_sg = start_of_day_sg + timedelta(days=1)

    start_utc = start_of_day_sg.astimezone(timezone.utc).isoformat()
    end_utc = start_of_next_day_sg.astimezone(timezone.utc).isoformat()

    logs_result = supabase.table("food_logs").select(
        "food_name, calories, protein, carbs, fats, logged_at"
    ).eq(
        "user_id", user_id
    ).gte(
        "logged_at", start_utc
    ).lt(
        "logged_at", end_utc
    ).execute()

    logs = logs_result.data or []

    total_calories = sum(float(item["calories"]) for item in logs)
    total_protein = sum(float(item["protein"]) for item in logs)
    total_carbs = sum(float(item["carbs"]) for item in logs)
    total_fats = sum(float(item["fats"]) for item in logs)

    goal_result = supabase.table("user_goals").select(
        "calorie_goal, protein_goal, carbs_goal, fats_goal"
    ).eq(
        "user_id", user_id
    ).execute()

    if goal_result.data:
        goals = goal_result.data[0]
        calorie_goal = float(goals["calorie_goal"])
        protein_goal = float(goals["protein_goal"])
        carbs_goal = float(goals["carbs_goal"])
        fats_goal = float(goals["fats_goal"])
    else:
        calorie_goal = 2000
        protein_goal = 120
        carbs_goal = 200
        fats_goal = 60

    if logs:
        food_lines = "\n".join(
            [
                f"- {item['food_name']}: {float(item['calories']):.0f} kcal"
                for item in logs
            ]
        )
    else:
        food_lines = "No food logged yet."

    await update.message.reply_text(
        "Today’s progress:\n\n"
        f"Calories: {total_calories:.0f} / {calorie_goal:.0f} kcal\n"
        f"{progress_bar(total_calories, calorie_goal)}\n\n"
        f"Protein: {total_protein:g} / {protein_goal:g}g\n"
        f"{progress_bar(total_protein, protein_goal)}\n\n"
        f"Carbs: {total_carbs:g} / {carbs_goal:g}g\n"
        f"{progress_bar(total_carbs, carbs_goal)}\n\n"
        f"Fats: {total_fats:g} / {fats_goal:g}g\n"
        f"{progress_bar(total_fats, fats_goal)}\n\n"
        f"Logged foods:\n{food_lines}"
    )

# set goal 
async def set_goal(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user

    if not is_allowed(telegram_user.id):
        await update.message.reply_text("Sorry, this bot is private.")
        return

    args = context.args

    if len(args) != 4:
        await update.message.reply_text(
            "Usage:\n/setgoal calories protein carbs fats\n\n"
            "Example:\n/setgoal 2000 140 220 60"
        )
        return

    try:
        calorie_goal = float(args[0])
        protein_goal = float(args[1])
        carbs_goal = float(args[2])
        fats_goal = float(args[3])
    except ValueError:
        await update.message.reply_text(
            "Goals must be numbers.\n\nExample:\n/setgoal 2000 140 220 60"
        )
        return

    user_result = supabase.table("users").select("id").eq(
        "telegram_id", telegram_user.id
    ).execute()

    if not user_result.data:
        await update.message.reply_text("Please run /start first.")
        return

    user_id = user_result.data[0]["id"]

    supabase.table("user_goals").upsert({
        "user_id": user_id,
        "calorie_goal": calorie_goal,
        "protein_goal": protein_goal,
        "carbs_goal": carbs_goal,
        "fats_goal": fats_goal,
    }, on_conflict="user_id").execute()

    await update.message.reply_text(
        "Daily goals updated:\n"
        f"Calories: {calorie_goal:.0f} kcal\n"
        f"Protein: {protein_goal:g}g\n"
        f"Carbs: {carbs_goal:g}g\n"
        f"Fats: {fats_goal:g}g"
    )

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user

    if not is_allowed(telegram_user.id):
        await update.message.reply_text("Sorry, this bot is private.")
        return

    # Save user if not already saved
    supabase.table("users").upsert({
        "telegram_id": telegram_user.id,
        "username": telegram_user.username,
        "first_name": telegram_user.first_name,
    }, on_conflict="telegram_id").execute()

    await update.message.reply_text(
        f"Hello {telegram_user.first_name}! Macro tracker is ready."
    )

#delete 
async def delete_log(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user

    if not is_allowed(telegram_user.id):
        await update.message.reply_text("Sorry, this bot is private.")
        return

    user_result = supabase.table("users").select("id").eq(
        "telegram_id", telegram_user.id
    ).execute()

    if not user_result.data:
        await update.message.reply_text("Please run /start first.")
        return

    user_id = user_result.data[0]["id"]

    # Singapore timezone UTC+8
    sg_tz = timezone(timedelta(hours=8))
    now_sg = datetime.now(sg_tz)

    start_of_day_sg = now_sg.replace(hour=0, minute=0, second=0, microsecond=0)
    start_of_next_day_sg = start_of_day_sg + timedelta(days=1)

    start_utc = start_of_day_sg.astimezone(timezone.utc).isoformat()
    end_utc = start_of_next_day_sg.astimezone(timezone.utc).isoformat()

    result = supabase.table("food_logs").select(
        "id, food_name, calories, protein, carbs, fats, logged_at"
    ).eq(
        "user_id", user_id
    ).gte(
        "logged_at", start_utc
    ).lt(
        "logged_at", end_utc
    ).order(
        "logged_at", desc=True
    ).execute()

    logs = result.data or []

    if not logs:
        await update.message.reply_text("No food logged today to delete.")
        return

    keyboard = []

    for row in logs:
        label = f"{row['food_name']} · {float(row['calories']):.0f} kcal"

        # Telegram button labels should not be too long
        if len(label) > 60:
            label = label[:57] + "..."

        keyboard.append([
            InlineKeyboardButton(
                label,
                callback_data=f"delete_log_{row['id']}"
            )
        ])

    await update.message.reply_text(
        "Select a food log to delete:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def handle_delete_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    telegram_user = query.from_user

    if not is_allowed(telegram_user.id):
        await query.edit_message_text("Sorry, this bot is private.")
        return

    if not query.data.startswith("delete_log_"):
        return

    log_id = query.data.replace("delete_log_", "")

    user_result = supabase.table("users").select("id").eq(
        "telegram_id", telegram_user.id
    ).execute()

    if not user_result.data:
        await query.edit_message_text("Please run /start first.")
        return

    user_id = user_result.data[0]["id"]

    # Verify ownership before deleting
    result = supabase.table("food_logs").select(
        "id, food_name, calories"
    ).eq(
        "id", log_id
    ).eq(
        "user_id", user_id
    ).execute()

    if not result.data:
        await query.edit_message_text("Food log not found or not yours.")
        return

    log_item = result.data[0]

    supabase.table("food_logs").delete().eq(
        "id", log_id
    ).eq(
        "user_id", user_id
    ).execute()

    await query.edit_message_text(
        f"✅ Deleted: {log_item['food_name']} "
        f"({float(log_item['calories']):.0f} kcal)"
    )

#save food
async def save_food(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user

    if not is_allowed(telegram_user.id):
        await update.message.reply_text("Sorry, this bot is private.")
        return

    food_name = " ".join(context.args).strip()

    if not food_name:
        await update.message.reply_text(
            "Usage:\n/savefood food name\n\nExample:\n/savefood chicken breast"
        )
        return

    context.user_data["pending_save_food_name"] = food_name

    await update.message.reply_text(
        f"Saving food: {food_name}\n\n"
        "Reply with macros in this format:\n"
        "calories protein carbs fats\n\n"
        "Example:\n250 45 0 8"
    )

async def foods(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user

    if not is_allowed(telegram_user.id):
        await update.message.reply_text("Sorry, this bot is private.")
        return

    user_result = supabase.table("users").select("id").eq(
        "telegram_id", telegram_user.id
    ).execute()

    if not user_result.data:
        await update.message.reply_text("Please run /start first.")
        return

    user_id = user_result.data[0]["id"]

    result = supabase.table("saved_foods").select(
        "id, food_name, calories, protein, carbs, fats"
    ).eq(
        "user_id", user_id
    ).order(
        "created_at", desc=True
    ).execute()

    saved_foods = result.data or []

    if not saved_foods:
        await update.message.reply_text(
            "No saved foods yet.\n\n"
            "Use /savefood to save one."
        )
        return

    keyboard = []

    for row in saved_foods:
        label = f"{row['food_name']} · {float(row['calories']):.0f} kcal"

        if len(label) > 60:
            label = label[:57] + "..."

        keyboard.append([
            InlineKeyboardButton(
                label,
                callback_data=f"log_saved_{row['id']}"
            )
        ])

    await update.message.reply_text(
        "Select a saved food to log:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def handle_saved_food_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    telegram_user = query.from_user

    if not is_allowed(telegram_user.id):
        await query.edit_message_text("Sorry, this bot is private.")
        return

    if not query.data.startswith("log_saved_"):
        return

    saved_food_id = query.data.replace("log_saved_", "")

    user_result = supabase.table("users").select("id").eq(
        "telegram_id", telegram_user.id
    ).execute()

    if not user_result.data:
        await query.edit_message_text("Please run /start first.")
        return

    user_id = user_result.data[0]["id"]

    result = supabase.table("saved_foods").select(
        "id, food_name, calories, protein, carbs, fats, serving_text"
    ).eq(
        "id", saved_food_id
    ).eq(
        "user_id", user_id
    ).execute()

    if not result.data:
        await query.edit_message_text("Saved food not found or not yours.")
        return

    food = result.data[0]


    supabase.table("food_logs").insert({
        "user_id": user_id,
        "food_name": food["food_name"],
        "calories": food["calories"],
        "protein": food["protein"],
        "carbs": food["carbs"],
        "fats": food["fats"],
        "serving_text": food.get("serving_text"),
    }).execute()

    await query.edit_message_text(
        f"Logged: {food['food_name']}\n"
        f"{float(food['calories']):.0f} kcal | "
        f"P {float(food['protein']):g}g | "
        f"C {float(food['carbs']):g}g | "
        f"F {float(food['fats']):g}g"
    )

#delete saved food: 
async def delete_saved_food(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user

    if not is_allowed(telegram_user.id):
        await update.message.reply_text("Sorry, this bot is private.")
        return

    user_result = supabase.table("users").select("id").eq(
        "telegram_id", telegram_user.id
    ).execute()

    if not user_result.data:
        await update.message.reply_text("Please run /start first.")
        return

    user_id = user_result.data[0]["id"]

    result = supabase.table("saved_foods").select(
        "id, food_name, calories"
    ).eq(
        "user_id", user_id
    ).order(
        "created_at", desc=True
    ).execute()

    saved_foods = result.data or []

    if not saved_foods:
        await update.message.reply_text("No saved foods to delete.")
        return

    keyboard = []

    for row in saved_foods:
        label = f"{row['food_name']} · {float(row['calories']):.0f} kcal"

        if len(label) > 60:
            label = label[:57] + "..."

        keyboard.append([
            InlineKeyboardButton(
                label,
                callback_data=f"delete_saved_{row['id']}"
            )
        ])

    await update.message.reply_text(
        "Select a saved food to delete:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def handle_delete_saved_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    telegram_user = query.from_user

    if not is_allowed(telegram_user.id):
        await query.edit_message_text("Sorry, this bot is private.")
        return

    if not query.data.startswith("delete_saved_"):
        return

    saved_food_id = query.data.replace("delete_saved_", "")

    user_result = supabase.table("users").select("id").eq(
        "telegram_id", telegram_user.id
    ).execute()

    if not user_result.data:
        await query.edit_message_text("Please run /start first.")
        return

    user_id = user_result.data[0]["id"]

    result = supabase.table("saved_foods").select(
        "id, food_name, calories"
    ).eq(
        "id", saved_food_id
    ).eq(
        "user_id", user_id
    ).execute()

    if not result.data:
        await query.edit_message_text("Saved food not found or not yours.")
        return

    food = result.data[0]

    supabase.table("saved_foods").delete().eq(
        "id", saved_food_id
    ).eq(
        "user_id", user_id
    ).execute()

    await query.edit_message_text(
        f"✅ Deleted saved food: {food['food_name']} "
        f"({float(food['calories']):.0f} kcal)"
    )

#/estimate
async def show_estimate_confirmation(update_or_query, estimate):
    source_text = estimate.get("source") or "Estimate"
    notes_text = estimate.get("notes") or ""

    msg = (
        f"Found estimate:\n\n"
        f"{estimate['food_name']}\n"
        f"Portion: {estimate.get('portion_text') or '-'}\n\n"
        f"{float(estimate['estimated_calories']):.0f} kcal | "
        f"P {float(estimate['estimated_protein']):g}g | "
        f"C {float(estimate['estimated_carbs']):g}g | "
        f"F {float(estimate['estimated_fats']):g}g\n\n"
        f"Source: {source_text}"
    )

    if notes_text:
        msg += f"\nNotes: {notes_text}"

    msg += "\n\nLog this?"

    keyboard = [
        [
            InlineKeyboardButton("✅ Log", callback_data=f"log_estimate_{estimate['id']}"),
            InlineKeyboardButton("Cancel", callback_data="cancel_estimate"),
        ]
    ]

    reply_markup = InlineKeyboardMarkup(keyboard)

    # Normal command message
    if hasattr(update_or_query, "message"):
        await update_or_query.message.reply_text(msg, reply_markup=reply_markup)
    else:
        # Callback query
        await update_or_query.edit_message_text(msg, reply_markup=reply_markup)

async def estimate_food(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user

    if not is_allowed(telegram_user.id):
        await update.message.reply_text("Sorry, this bot is private.")
        return

    search_text = " ".join(context.args).strip()

    if not search_text:
        await update.message.reply_text(
            "Usage:\n/estimate food name\n\n"
            "Example:\n/estimate mcspicy"
        )
        return

    user_result = supabase.table("users").select("id").eq(
        "telegram_id", telegram_user.id
    ).execute()

    if not user_result.data:
        await update.message.reply_text("Please run /start first.")
        return

    user_id = user_result.data[0]["id"]

    result = supabase.table("food_estimates").select(
        "id, food_name, portion_text, estimated_calories, estimated_protein, "
        "estimated_carbs, estimated_fats, source, notes, user_id"
    ).ilike(
        "food_name", f"%{search_text}%"
    ).or_(
        f"user_id.is.null,user_id.eq.{user_id}"
    ).limit(10).execute()

    estimates = result.data or []

    if not estimates:
        await update.message.reply_text(
            f"No estimate found for: {search_text}\n\n"
            "Use /log to log it manually."
        )
        return

    exact_matches = [
        item for item in estimates
        if item["food_name"].lower() == search_text.lower()
    ]

    # If exact match found, show confirmation directly
    if len(exact_matches) == 1:
        estimate = exact_matches[0]
        await show_estimate_confirmation(update, estimate)
        return

    # If only one result found, show confirmation directly
    if len(estimates) == 1:
        estimate = estimates[0]
        await show_estimate_confirmation(update, estimate)
        return

    # Multiple matches: show selection list first
    keyboard = []

    for row in estimates:
        label = (
            f"{row['food_name']} · "
            f"{float(row['estimated_calories']):.0f} kcal"
        )

        if len(label) > 60:
            label = label[:57] + "..."

        keyboard.append([
            InlineKeyboardButton(
                label,
                callback_data=f"select_estimate_{row['id']}"
            )
        ])

    await update.message.reply_text(
        f"Multiple matches found for: {search_text}\nSelect one:",
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

async def handle_select_estimate_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    telegram_user = query.from_user

    if not is_allowed(telegram_user.id):
        await query.edit_message_text("Sorry, this bot is private.")
        return

    estimate_id = query.data.replace("select_estimate_", "")

    user_result = supabase.table("users").select("id").eq(
        "telegram_id", telegram_user.id
    ).execute()

    if not user_result.data:
        await query.edit_message_text("Please run /start first.")
        return

    user_id = user_result.data[0]["id"]

    result = supabase.table("food_estimates").select(
        "id, food_name, portion_text, estimated_calories, estimated_protein, "
        "estimated_carbs, estimated_fats, source, notes, user_id"
    ).eq(
        "id", estimate_id
    ).or_(
        f"user_id.is.null,user_id.eq.{user_id}"
    ).execute()

    if not result.data:
        await query.edit_message_text("Estimate not found or not available to you.")
        return

    estimate = result.data[0]
    await show_estimate_confirmation(query, estimate)

async def handle_estimate_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    telegram_user = query.from_user

    if not is_allowed(telegram_user.id):
        await query.edit_message_text("Sorry, this bot is private.")
        return

    estimate_id = query.data.replace("log_estimate_", "")

    user_result = supabase.table("users").select("id").eq(
        "telegram_id", telegram_user.id
    ).execute()

    if not user_result.data:
        await query.edit_message_text("Please run /start first.")
        return

    user_id = user_result.data[0]["id"]

    result = supabase.table("food_estimates").select(
        "id, food_name, portion_text, estimated_calories, estimated_protein, "
        "estimated_carbs, estimated_fats, source, notes, user_id"
    ).eq(
        "id", estimate_id
    ).or_(
        f"user_id.is.null,user_id.eq.{user_id}"
    ).execute()

    if not result.data:
        await query.edit_message_text("Estimate not found or not available to you.")
        return

    estimate = result.data[0]

    supabase.table("food_logs").insert({
        "user_id": user_id,
        "estimate_id": estimate["id"],
        "food_name": estimate["food_name"],
        "calories": estimate["estimated_calories"],
        "protein": estimate["estimated_protein"],
        "carbs": estimate["estimated_carbs"],
        "fats": estimate["estimated_fats"],
        "serving_text": estimate.get("portion_text"),
    }).execute()

    await query.edit_message_text(
        f"Logged estimate: {estimate['food_name']}\n"
        f"Portion: {estimate.get('portion_text') or '-'}\n\n"
        f"{float(estimate['estimated_calories']):.0f} kcal | "
        f"P {float(estimate['estimated_protein']):g}g | "
        f"C {float(estimate['estimated_carbs']):g}g | "
        f"F {float(estimate['estimated_fats']):g}g"
    )

async def handle_cancel_estimate_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    await query.edit_message_text("Estimate not logged.")

#/help
async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    telegram_user = update.effective_user

    if not is_allowed(telegram_user.id):
        await update.message.reply_text("Sorry, this bot is private.")
        return

    msg = (
        "*Macro Tracker*\n\n"
        "*Log food manually:*\n"
        "/log `food name`\n"
        "e.g. `/log chicken breast`\n"
        "e.g. `/log rice 150g`\n"
        "I’ll ask for calories, protein, carbs, and fats.\n\n"

        "*Set daily goals:*\n"
        "`/setgoal calories protein carbs fats`\n"
        "e.g. `/setgoal 2000 140 220 60`\n\n"

        "*Commands:*\n"
        "/today - today’s total and goal progress\n"
        "/delete - delete one of today’s logged foods\n"
        "/savefood - save a reusable food item\n"
        "/foods - log from saved foods\n"
        "/deletefood - delete a saved food\n"
        "/estimate `food name` - search estimated macros then logs item\n"
        "/help - show this message\n"
        "/start - start the bot"
    )

    await update.message.reply_text(msg, parse_mode="Markdown")

def main():
    app = ApplicationBuilder().token(TELEGRAM_BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("log", log_food))
    app.add_handler(CommandHandler("today", today))
    app.add_handler(CommandHandler("setgoal", set_goal))
    app.add_handler(CommandHandler("delete", delete_log))
    app.add_handler(CommandHandler("savefood", save_food))
    app.add_handler(CommandHandler("foods", foods))
    app.add_handler(CommandHandler("deletefood", delete_saved_food))
    app.add_handler(CommandHandler("help", help_command))
    app.add_handler(CommandHandler("estimate", estimate_food))

    app.add_handler(CallbackQueryHandler(handle_select_estimate_callback, pattern="^select_estimate_"))
    app.add_handler(CallbackQueryHandler(handle_estimate_callback, pattern="^log_estimate_"))
    app.add_handler(CallbackQueryHandler(handle_cancel_estimate_callback, pattern="^cancel_estimate$"))
    app.add_handler(CallbackQueryHandler(handle_delete_saved_callback, pattern="^delete_saved_"))
    app.add_handler(CallbackQueryHandler(handle_saved_food_callback, pattern="^log_saved_"))    
    app.add_handler(CallbackQueryHandler(handle_delete_callback, pattern="^delete_log_"))
    
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_macro_reply))

    print("Bot is running...")
    app.run_polling()


if __name__ == "__main__":
    main()