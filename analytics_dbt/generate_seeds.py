"""Regenerate the deterministic public gaming exercise fixtures."""

import csv
from datetime import date, datetime, timedelta
from pathlib import Path

START = date(2026, 1, 1)
END = date(2026, 2, 15)
COUNTRIES = ("DE", "US", "GB", "CA")
ROOT = Path(__file__).resolve().parent / "seeds"


def sessions(player_number, age, day):
    morning = (player_number * 3 + age) % 12 + 4
    hours = [morning, 20] if player_number % 9 == 0 else [morning]
    minute = (player_number * 7 + age) % 20
    for hour in hours:
        session = datetime.combine(day, datetime.min.time()).replace(hour=hour, minute=minute)
        rows = [("session_start", 0, 0), ("level_start", 0, 0)]
        if (age + player_number) % 5:
            rows.extend([("level_complete", 0, 0), ("coin_earned", 0, 10 + player_number % 9)])
        if (age + player_number) % 6 == 0:
            rows.append(("coin_spent", 0, -(4 + player_number % 5)))
        purchase_cadence = 6 if player_number % 2 else 4
        if (age * 3 + player_number) % purchase_cadence == 0:
            amount = (199, 499, 799)[(age + player_number) % 3]
            rows.append(("purchase", amount, 0))
        for offset, (kind, cents, coins) in enumerate(rows):
            yield session + timedelta(minutes=offset * 2), kind, cents, coins


def generate():
    events = []
    with (ROOT / "players.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["player_id", "signup_date", "variant", "country"])
        for player_number in range(1, 65):
            player = f"p{player_number:03d}"
            signup = START + timedelta(days=(player_number - 1) // 4 * 2)
            variant = "A" if player_number % 2 else "B"
            country = COUNTRIES[((player_number - 1) // 2 + 1) % len(COUNTRIES)]
            writer.writerow([player, signup, variant, country])
            for age in range((END - signup).days + 1):
                inactive = (age * 7 + player_number * 3) % 13 >= 4
                churned = age > 12 and player_number % 7 == 0
                if age and (inactive or churned):
                    continue
                for at, kind, cents, coins in sessions(player_number, age, signup + timedelta(days=age)):
                    events.append((at, player, kind, cents, coins))
    with (ROOT / "events.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["event_id", "player_id", "event_at", "event_type", "amount_cents", "coins"])
        for sequence, (at, player, kind, cents, coins) in enumerate(sorted(events), start=1):
            writer.writerow([f"e{sequence:05d}", player, str(at), kind, cents, coins])


if __name__ == "__main__":
    generate()
