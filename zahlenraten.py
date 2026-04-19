#!/usr/bin/env python3
"""Zahlenraten — ein kleines Konsolen-Spiel."""

import random


def spiel(minimum: int = 1, maximum: int = 100) -> None:
    ziel = random.randint(minimum, maximum)
    versuche = 0
    print(f"Ich denke an eine Zahl zwischen {minimum} und {maximum}.")

    while True:
        eingabe = input("Dein Tipp: ").strip()
        if eingabe.lower() in {"q", "quit", "exit"}:
            print(f"Schade! Die Zahl war {ziel}.")
            return

        try:
            tipp = int(eingabe)
        except ValueError:
            print("Bitte eine ganze Zahl eingeben (oder 'q' zum Beenden).")
            continue

        versuche += 1
        if tipp < ziel:
            print("Zu niedrig.")
        elif tipp > ziel:
            print("Zu hoch.")
        else:
            print(f"Richtig! Du hast {versuche} Versuche gebraucht.")
            return


if __name__ == "__main__":
    spiel()
