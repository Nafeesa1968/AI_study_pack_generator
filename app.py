"""Calorie Tracker for everyday Pakistani meals.

Streamlit UI + free Groq model for meal ideas. Data is saved in JSON files.
Run locally:  streamlit run app.py
"""
import json
import os
import re
import uuid
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

import pandas as pd
import streamlit as st

st.set_page_config(page_title="Calorie Tracker", page_icon="🍛", layout="centered")

# ----------------------------------------------------------------------------
# Settings
# ----------------------------------------------------------------------------
DATA_DIR = "user_data"
TODAY = datetime.now(ZoneInfo("Asia/Karachi")).date()  # Pakistan date, not server date
MEALS = ["Breakfast", "Lunch", "Dinner", "Snacks"]

ACTIVITY = {
    "Sedentary (little or no exercise)": 1.2,
    "Lightly active (exercise 1-3 days/week)": 1.375,
    "Moderately active (exercise 3-5 days/week)": 1.55,
    "Very active (hard exercise 6-7 days/week)": 1.725,
}
# Daily calorie change for each goal (7,700 kcal is roughly 1 kg of body weight)
GOALS = {
    "Maintain weight": 0,
    "Gradual loss (about 0.4 kg per week)": -400,
    "Gradual gain (about 0.3 kg per week)": 300,
}
MIN_KCAL = {"Male": 1500, "Female": 1200}  # never go below this
MACRO_SPLIT = {"protein": 0.20, "carbs": 0.50, "fat": 0.30}  # share of calories
KCAL_PER_G = {"protein": 4, "carbs": 4, "fat": 9}

# name, household portion, grams, kcal, protein g, carbs g, fat g (all per ONE portion)
# Values are typical home-cooking averages. Real dishes vary with oil, size and recipe.
FOODS = [
    ("Roti (wheat)", "1 medium roti", 40, 120, 3.5, 22, 1.5),
    ("Phulka / chapati (thin)", "1 thin phulka", 30, 85, 2.8, 17, 0.5),
    ("Paratha (plain)", "1 paratha", 80, 260, 5, 33, 12),
    ("Aloo paratha", "1 paratha", 120, 300, 6, 42, 12),
    ("Naan", "1 naan", 90, 260, 8, 45, 5),
    ("Puri", "1 puri", 40, 140, 2.5, 16, 7.5),
    ("Bread slice (white)", "1 slice", 30, 80, 2.7, 15, 1),
    ("Rusk", "1 piece", 12, 50, 1.2, 9, 1),
    ("Plain biscuit", "1 tea biscuit", 10, 45, 0.6, 7, 1.7),
    ("Chawal (boiled rice)", "1 cup cooked", 160, 205, 4, 45, 0.4),
    ("Chicken biryani", "1 plate", 300, 480, 22, 60, 16),
    ("Chicken pulao", "1 plate", 250, 400, 18, 55, 12),
    ("Daal masoor / moong", "1 katori", 150, 160, 9, 22, 4),
    ("Daal chana", "1 katori", 150, 200, 10, 25, 6),
    ("Daal mash", "1 katori", 150, 180, 10, 20, 6),
    ("Chana masala (chole)", "1 katori", 150, 230, 10, 30, 7),
    ("Rajma (red beans)", "1 katori", 150, 190, 10, 28, 4),
    ("Chicken salan (curry)", "1 katori", 150, 250, 20, 6, 16),
    ("Chicken karahi", "1 katori", 150, 270, 22, 5, 18),
    ("Beef / mutton salan", "1 katori", 150, 320, 22, 6, 24),
    ("Aloo gosht", "1 katori", 200, 330, 20, 14, 21),
    ("Nihari", "1 bowl", 250, 450, 28, 10, 33),
    ("Haleem", "1 bowl", 250, 330, 20, 28, 15),
    ("Chicken tikka", "1 piece", 80, 130, 17, 2, 6),
    ("Chicken breast (grilled)", "100 g", 100, 165, 31, 0, 3.6),
    ("Seekh kebab", "1 piece", 50, 120, 8, 2, 9),
    ("Chapli kebab", "1 kebab", 80, 220, 12, 6, 16),
    ("Shami kebab", "1 kebab", 40, 90, 6, 5, 5),
    ("Fish (fried)", "1 piece", 100, 230, 20, 8, 13),
    ("Egg (boiled)", "1 egg", 50, 75, 6, 0.5, 5),
    ("Egg (fried)", "1 egg", 50, 90, 6, 0.5, 7),
    ("Omelette", "1 egg omelette", 60, 120, 7, 1, 9),
    ("Aloo sabzi", "1 katori", 150, 170, 3, 22, 8),
    ("Bhindi (okra)", "1 katori", 150, 140, 3, 10, 10),
    ("Saag / palak", "1 katori", 150, 200, 8, 8, 15),
    ("Mixed vegetable sabzi", "1 katori", 150, 120, 3, 12, 7),
    ("Samosa", "1 samosa", 60, 150, 3, 17, 8),
    ("Pakora", "4 pieces", 60, 180, 4, 15, 11),
    ("Dahi (yogurt)", "1 katori", 100, 60, 3.5, 4.5, 3.3),
    ("Raita", "1 katori", 100, 55, 3, 5, 2.5),
    ("Lassi (sweet)", "1 glass (250 ml)", 250, 200, 6, 30, 6),
    ("Lassi (salted)", "1 glass (250 ml)", 250, 110, 6, 9, 5),
    ("Milk (full cream)", "1 glass (250 ml)", 250, 160, 8, 12, 9),
    ("Chai (milk + sugar)", "1 cup (150 ml)", 150, 70, 2, 9, 3),
    ("Chai (milk, no sugar)", "1 cup (150 ml)", 150, 35, 2, 3, 2),
    ("Soft drink", "1 can (330 ml)", 330, 140, 0, 35, 0),
    ("Banana", "1 medium", 118, 105, 1.3, 27, 0.4),
    ("Apple", "1 medium", 180, 95, 0.5, 25, 0.3),
    ("Mango", "1 cup sliced", 165, 100, 1.4, 25, 0.6),
    ("Fruit chaat", "1 bowl", 150, 110, 1, 27, 0.5),
    ("Dates (khajoor)", "2 dates", 20, 55, 0.4, 15, 0),
    ("Suji halwa", "1 serving", 100, 280, 3, 40, 12),
    ("Kheer", "1 katori", 150, 230, 6, 34, 8),
    ("Gulab jamun", "1 piece", 50, 150, 2, 22, 6),
    ("Jalebi", "1 piece", 40, 140, 1, 27, 3.5),
    ("Cooking oil / ghee", "1 teaspoon", 5, 45, 0, 0, 5),
    ("Sugar", "1 teaspoon", 4, 16, 0, 4, 0),
]

# ----------------------------------------------------------------------------
# Styling (no fixed colours, so it follows the light/dark theme)
# ----------------------------------------------------------------------------
st.markdown(
    """
    <style>
    .block-container {max-width: 760px; padding-top: 2rem;}
    .stButton > button, .stFormSubmitButton > button, .stDownloadButton > button {
        min-height: 3rem; font-size: 1.05rem; font-weight: 600;
        border-radius: 12px; width: 100%;
    }
    .stTabs [data-baseweb="tab"] {font-size: 1.05rem; padding: 0.6rem 0.9rem;}
    [data-testid="stMetricValue"] {font-size: 2rem;}
    </style>
    """,
    unsafe_allow_html=True,
)


# ----------------------------------------------------------------------------
# Saving and loading
# ----------------------------------------------------------------------------
def clean_name(name):
    return re.sub(r"[^a-z0-9_-]", "", name.strip().lower())


def load_data(user):
    try:
        with open(os.path.join(DATA_DIR, user + ".json"), encoding="utf-8") as f:
            data = json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        data = {}
    return normalise(data)


def normalise(data):
    data.setdefault("profile", {})
    data.setdefault("custom_foods", [])
    data.setdefault("log", [])
    return data


def save_data():
    os.makedirs(DATA_DIR, exist_ok=True)
    path = os.path.join(DATA_DIR, st.session_state.user + ".json")
    with open(path, "w", encoding="utf-8") as f:
        json.dump(st.session_state.data, f, indent=2)


def done(message):
    """Save, remember a message, and refresh the page."""
    save_data()
    st.session_state.flash = message
    st.rerun()


def get_secret(name):
    try:
        return st.secrets[name]
    except Exception:
        return os.environ.get(name)


# ----------------------------------------------------------------------------
# Calculations
# ----------------------------------------------------------------------------
def calc_target(p):
    """Return (result, reason). result is None when no target may be given."""
    if not p:
        return None, "no_profile"
    if p["age"] < 18:
        return None, "under18"
    if p.get("pregnant_or_bf"):
        return None, "pregnant"
    male = p["sex"] == "Male"
    bmr = 10 * p["weight"] + 6.25 * p["height_cm"] - 5 * p["age"] + (5 if male else -161)
    factor = ACTIVITY[p["activity"]]
    tdee = bmr * factor
    adjust = GOALS[p["goal"]]
    raw = tdee + adjust
    floor = MIN_KCAL[p["sex"]]
    target = round(max(raw, floor))
    return {
        "bmr": bmr, "factor": factor, "tdee": tdee, "adjust": adjust,
        "raw": raw, "floor": floor, "target": target,
        "macros": {k: target * share / KCAL_PER_G[k] for k, share in MACRO_SPLIT.items()},
    }, None


def entry_fields(food, servings, meal):
    f = foods[food]
    return {
        "meal": meal, "food": food, "portion": f["portion"], "servings": servings,
        "kcal": f["kcal"] * servings, "protein": f["protein"] * servings,
        "carbs": f["carbs"] * servings, "fat": f["fat"] * servings,
    }


def entries_on(day):
    return [e for e in data["log"] if e["date"] == day.isoformat()]


def totals(entries):
    return {k: sum(e[k] for e in entries) for k in ("kcal", "protein", "carbs", "fat")}


def show_message_for(reason):
    if reason == "under18":
        st.warning(
            "This app does not set calorie targets for anyone under 18, because growing "
            "bodies have different needs. Please speak with a doctor or a registered "
            "dietitian."
        )
    elif reason == "pregnant":
        st.warning(
            "This app does not set calorie targets during pregnancy or breastfeeding. "
            "Your needs are different, so please speak with your doctor or a registered "
            "dietitian."
        )
    else:
        st.info("Please fill in and save your profile first (Profile tab).")


# ----------------------------------------------------------------------------
# Groq (free model) for meal ideas
# ----------------------------------------------------------------------------
SYSTEM_PROMPT = (
    "You are a kind, practical food helper for people in Pakistan. Suggest simple home-style "
    "meals and snacks using household portions (roti, katori, cup, piece). Use warm, "
    "encouraging, non-judgmental language. Never use words like cheat, bad, guilty, "
    "sinful or junk. Do not give medical advice and never suggest skipping meals or "
    "eating very little. Reply in under 160 words as a short bulleted list, each idea "
    "with an approximate calorie count."
)


def ask_groq(prompt):
    key = get_secret("GROQ_API_KEY")
    if not key:
        return None, "The Groq API key is not set yet. See the setup guide (Secrets)."
    model = get_secret("GROQ_MODEL") or "llama-3.3-70b-versatile"
    try:
        from groq import Groq

        client = Groq(api_key=key)
        reply = client.chat.completions.create(
            model=model,
            messages=[{"role": "system", "content": SYSTEM_PROMPT},
                      {"role": "user", "content": prompt}],
            temperature=0.6,
            max_tokens=500,
        )
        return reply.choices[0].message.content, None
    except Exception as err:  # network, quota, wrong model name, etc.
        return None, f"Could not reach Groq right now ({type(err).__name__}). Please try again later."


# ----------------------------------------------------------------------------
# Load user data
# ----------------------------------------------------------------------------
st.title("🍛 Calorie Tracker")

st.sidebar.header("Your account")
user = clean_name(st.sidebar.text_input("Your name (your data is saved under it)", "guest")) or "guest"
if st.session_state.get("user") != user:
    st.session_state.user = user
    st.session_state.data = load_data(user)
data = st.session_state.data

st.sidebar.caption("Anyone who types the same name can see this data. Do not enter private details.")
st.sidebar.download_button(
    "⬇️ Download my backup", json.dumps(data, indent=2),
    file_name=f"calorie_tracker_{user}.json", mime="application/json",
)
backup = st.sidebar.file_uploader("Restore from a backup", type="json")
if backup and st.sidebar.button("Restore this backup"):
    try:
        st.session_state.data = normalise(json.load(backup))
        done("Backup restored.")
    except (json.JSONDecodeError, AttributeError):
        st.sidebar.error("That file is not a valid backup.")

if "flash" in st.session_state:
    st.toast(st.session_state.pop("flash"), icon="✅")

foods = {n: dict(portion=p, grams=g, kcal=k, protein=pr, carbs=c, fat=f)
         for n, p, g, k, pr, c, f in FOODS}
for cf in data["custom_foods"]:
    foods[cf["name"]] = cf

profile = data["profile"]
result, reason = calc_target(profile)

tab_dash, tab_log, tab_foods, tab_profile, tab_ideas = st.tabs(
    ["📊 Dashboard", "🍽️ Food log", "📖 Foods", "👤 Profile", "💡 Ideas"]
)

# ----------------------------------------------------------------------------
# Dashboard
# ----------------------------------------------------------------------------
with tab_dash:
    day_total = totals(entries_on(TODAY))
    st.subheader(f"Today, {TODAY.strftime('%A %d %B')}")
    if not result:
        show_message_for(reason)
        st.metric("Calories eaten today", f"{day_total['kcal']:.0f} kcal")
    else:
        target = result["target"]
        left = target - day_total["kcal"]
        c1, c2, c3 = st.columns(3)
        c1.metric("Eaten", f"{day_total['kcal']:.0f}")
        c2.metric("Target", f"{target}")
        c3.metric("Remaining", f"{max(left, 0):.0f}")
        st.progress(min(day_total["kcal"] / target, 1.0))
        if left < 0:
            st.info(f"You are about {abs(left):.0f} kcal above today's target. That is completely "
                    "okay. One day does not define your progress, and tomorrow is a fresh start.")
        elif day_total["kcal"] == 0:
            st.caption("Nothing logged yet today. Add your first meal in the Food log tab.")

        st.markdown("##### Macros today")
        cols = st.columns(3)
        for col, key, label in zip(cols, ("protein", "carbs", "fat"), ("Protein", "Carbs", "Fat")):
            goal_g = result["macros"][key]
            col.metric(label, f"{day_total[key]:.0f} g", f"of {goal_g:.0f} g", delta_color="off")
            col.progress(min(day_total[key] / goal_g, 1.0))

    st.markdown("##### Last 7 days")
    days = [TODAY - timedelta(days=i) for i in range(6, -1, -1)]
    trend = pd.DataFrame(
        {"Eaten (kcal)": [totals(entries_on(d))["kcal"] for d in days]},
        index=pd.to_datetime(days),
    )
    if result:
        trend["Target (kcal)"] = result["target"]
    st.line_chart(trend)
    logged = [v for v in trend["Eaten (kcal)"] if v > 0]
    if logged:
        st.caption(f"Average on days you logged: {sum(logged) / len(logged):.0f} kcal. "
                   "A day showing 0 means nothing was logged.")

# ----------------------------------------------------------------------------
# Food log
# ----------------------------------------------------------------------------
with tab_log:
    day = st.date_input("Date", TODAY, max_value=TODAY)
    st.markdown("#### Add food")
    meal = st.selectbox("Meal", MEALS)
    food = st.selectbox("Food (tap and type to search)", list(foods))
    servings = st.number_input("How many portions?", 0.25, 20.0, 1.0, 0.25)
    f = foods[food]
    st.caption(f"1 portion = {f['portion']} ({f['grams']:g} g). "
               f"You are adding {f['kcal'] * servings:.0f} kcal, "
               f"{f['protein'] * servings:.1f} g protein, {f['carbs'] * servings:.1f} g carbs, "
               f"{f['fat'] * servings:.1f} g fat.")
    if st.button("➕ Add to log", type="primary"):
        data["log"].append({"id": uuid.uuid4().hex[:8], "date": day.isoformat(),
                            **entry_fields(food, servings, meal)})
        done(f"Added {food}.")

    st.markdown(f"#### Eaten on {day.strftime('%d %B %Y')}")
    day_entries = entries_on(day)
    if not day_entries:
        st.caption("Nothing logged for this day yet.")
    for m in MEALS:
        items = [e for e in day_entries if e["meal"] == m]
        if items:
            st.markdown(f"**{m}**: {sum(e['kcal'] for e in items):.0f} kcal")
            for e in items:
                st.caption(f"{e['food']} × {e['servings']:g} ({e['portion']}) · {e['kcal']:.0f} kcal")

    if day_entries:
        st.markdown("#### Edit or delete")
        labels = {e["id"]: f"{e['meal']} · {e['food']} × {e['servings']:g}" for e in day_entries}
        chosen = st.selectbox("Choose an entry", list(labels), format_func=labels.get)
        e = next(x for x in day_entries if x["id"] == chosen)
        options = list(foods)
        new_meal = st.selectbox("Meal", MEALS, MEALS.index(e["meal"]), key=f"m_{chosen}")
        new_food = st.selectbox("Food", options,
                                options.index(e["food"]) if e["food"] in options else 0,
                                key=f"f_{chosen}")
        new_serv = st.number_input("Portions", 0.25, 20.0, float(e["servings"]), 0.25, key=f"s_{chosen}")
        b1, b2 = st.columns(2)
        if b1.button("💾 Save changes"):
            e.update(entry_fields(new_food, new_serv, new_meal))
            done("Entry updated.")
        if b2.button("🗑️ Delete entry"):
            data["log"] = [x for x in data["log"] if x["id"] != chosen]
            done("Entry deleted.")

# ----------------------------------------------------------------------------
# Foods database and custom foods
# ----------------------------------------------------------------------------
with tab_foods:
    st.subheader("Food database")
    st.caption("Typical values for one household portion. Real dishes vary with oil, size and recipe, "
               "so treat these as good estimates.")
    search = st.text_input("Search foods")
    custom_names = {c["name"] for c in data["custom_foods"]}
    table = pd.DataFrame([
        {"Food": n + (" ⭐" if n in custom_names else ""), "Portion": v["portion"], "Grams": v["grams"],
         "kcal": v["kcal"], "Protein g": v["protein"], "Carbs g": v["carbs"], "Fat g": v["fat"]}
        for n, v in foods.items() if search.lower() in n.lower()
    ])
    st.dataframe(table, hide_index=True, width="stretch")
    st.caption("⭐ = your own custom food")

    st.markdown("#### Add your own food")
    with st.form("custom_food", clear_on_submit=True):
        name = st.text_input("Food name")
        portion = st.text_input("Portion (for example: 1 plate, 1 piece)")
        grams = st.number_input("Grams per portion", 0.0, 2000.0, 100.0)
        kcal = st.number_input("Calories per portion", 0.0, 3000.0, 0.0)
        p_g = st.number_input("Protein (g)", 0.0, 300.0, 0.0)
        c_g = st.number_input("Carbs (g)", 0.0, 500.0, 0.0)
        f_g = st.number_input("Fat (g)", 0.0, 300.0, 0.0)
        submitted = st.form_submit_button("Save food", type="primary")
    if submitted:
        name = name.strip()
        if not name or not portion.strip() or grams <= 0 or kcal <= 0:
            st.error("Please enter a name, a portion, grams and calories.")
        elif name.lower() in (n.lower() for n in foods):
            st.error("A food with this name already exists. Please choose another name.")
        else:
            from_macros = 4 * p_g + 4 * c_g + 9 * f_g
            if from_macros and abs(from_macros - kcal) > 0.25 * kcal:
                st.warning(f"Your macros add up to about {from_macros:.0f} kcal, which differs from "
                           f"the {kcal:.0f} kcal you entered. Please double-check the label.")
            data["custom_foods"].append({"name": name, "portion": portion.strip(), "grams": grams,
                                         "kcal": kcal, "protein": p_g, "carbs": c_g, "fat": f_g})
            done(f"Saved {name}.")

    if data["custom_foods"]:
        remove = st.selectbox("Remove a custom food", [c["name"] for c in data["custom_foods"]])
        if st.button("Remove this food"):
            data["custom_foods"] = [c for c in data["custom_foods"] if c["name"] != remove]
            done("Custom food removed. Past log entries are kept.")

# ----------------------------------------------------------------------------
# Profile and the visible calculation
# ----------------------------------------------------------------------------
with tab_profile:
    st.subheader("Your profile")
    age = st.number_input("Age (years)", 1, 100, int(profile.get("age", 25)))
    sex = st.radio("Sex (used in the equation)", ["Male", "Female"],
                   index=["Male", "Female"].index(profile.get("sex", "Male")), horizontal=True)
    pregnant = False
    if sex == "Female":
        pregnant = st.checkbox("I am pregnant or breastfeeding", value=profile.get("pregnant_or_bf", False))

    saved_cm = float(profile.get("height_cm", 165))
    unit = st.radio("Height unit", ["cm", "ft / in"], horizontal=True)
    if unit == "cm":
        height_cm = st.number_input("Height (cm)", 100.0, 230.0, saved_cm, 1.0)
    else:
        total_in = saved_cm / 2.54
        c1, c2 = st.columns(2)
        feet = c1.number_input("Feet", 3, 7, min(7, max(3, int(total_in // 12))))
        inches = c2.number_input("Inches", 0, 11, min(11, int(round(total_in % 12))))
        height_cm = feet * 30.48 + inches * 2.54
        st.caption(f"= {height_cm:.0f} cm")

    weight = st.number_input("Weight (kg)", 20.0, 250.0, float(profile.get("weight", 70.0)), 0.5)
    acts = list(ACTIVITY)
    activity = st.selectbox("Activity level", acts,
                            acts.index(profile["activity"]) if profile.get("activity") in acts else 0)
    goals = list(GOALS)
    goal = st.selectbox("Goal", goals,
                        goals.index(profile["goal"]) if profile.get("goal") in goals else 0)

    if st.button("💾 Save profile", type="primary"):
        data["profile"] = {"age": age, "sex": sex, "pregnant_or_bf": pregnant, "height_cm": height_cm,
                           "weight": weight, "activity": activity, "goal": goal}
        done("Profile saved.")

    if not result:
        show_message_for(reason)
    else:
        r, p = result, profile
        sign = "+ 5" if p["sex"] == "Male" else "− 161"
        st.markdown("#### How your daily target is calculated")
        st.markdown(
            f"**Step 1: Basal metabolic rate** (Mifflin-St Jeor): the calories your body uses at rest.  \n"
            f"`BMR = 10 × weight + 6.25 × height − 5 × age {sign}`  \n"
            f"`BMR = 10 × {p['weight']:g} + 6.25 × {p['height_cm']:.0f} − 5 × {p['age']} {sign} "
            f"= {r['bmr']:.0f} kcal`\n\n"
            f"**Step 2: Activity factor**, for daily movement.  \n"
            f"`{r['bmr']:.0f} × {r['factor']} = {r['tdee']:.0f} kcal` (to maintain your weight)\n\n"
            f"**Step 3: Your goal**  \n"
            f"`{r['tdee']:.0f} {r['adjust']:+d} = {r['raw']:.0f} kcal`"
        )
        if r["raw"] < r["floor"]:
            st.markdown(f"**Step 4: Safe minimum.** Your result is below the safe minimum of "
                        f"{r['floor']} kcal, so your target is raised to {r['floor']} kcal.")
        else:
            st.markdown(f"**Step 4: Safe minimum.** The safe minimum is {r['floor']} kcal. "
                        "Your result is above it, so nothing changes.")
        m = r["macros"]
        st.success(f"Your daily target: **{r['target']} kcal**")
        st.markdown(
            f"**Macro targets** (protein 20%, carbs 50%, fat 30% of calories; protein and carbs have 4 kcal "
            f"per gram, fat has 9):  \nProtein {m['protein']:.0f} g · Carbs {m['carbs']:.0f} g · "
            f"Fat {m['fat']:.0f} g"
        )
        st.caption("This is a general estimate, not medical advice. If you have a medical condition, or a "
                   "history of disordered eating, please check with a doctor or dietitian first.")

# ----------------------------------------------------------------------------
# Ideas (Groq)
# ----------------------------------------------------------------------------
with tab_ideas:
    st.subheader("Meal ideas")
    st.caption("Friendly suggestions from a free AI model, based on what you have left today.")
    if not result:
        show_message_for(reason)
    else:
        wishes = st.text_input("Any preferences? (for example: vegetarian, no dairy, quick to make)")
        if st.button("✨ Suggest ideas"):
            eaten_today = entries_on(TODAY)
            left = max(result["target"] - totals(eaten_today)["kcal"], 0)
            prompt = (
                f"The person has about {left:.0f} kcal left today. "
                f"Already eaten today: {', '.join(e['food'] for e in eaten_today) or 'nothing yet'}. "
                f"Preferences: {wishes or 'none'}. Suggest 3 balanced ideas that fit. "
                "If under 150 kcal remain, suggest only a light snack or a cup of chai."
            )
            with st.spinner("Thinking..."):
                text, error = ask_groq(prompt)
            if error:
                st.error(error)
            else:
                st.markdown(text)
                st.caption("AI suggestions are approximate. Please check portions against the Foods tab.")

st.divider()
st.caption("This app gives general information only and is not a substitute for advice from a doctor "
           "or registered dietitian.")
