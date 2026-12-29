"""Recalculate elapsed agent times, without rerunning or retiming the work."""

from math import ceil


def first_trial():
    """Observed seconds per task, standalone first and shared helper second."""
    return {
        "initial adapter": (35.532361, 26.762580),
        "additional interruption": (14.978807, 25.019854),
    }


def compare(control, helper):
    """A positive percentage means the shared arm took less time."""
    return (control - helper) / control * 100


def followup_trial():
    """Monotonic clock intervals, with setup kept out of the change total."""
    rows = {
        "setup": (0.2402687, 10.1687573),
        "unknown": (13.8815322, 29.2429593),
        "scoped": (24.8638608, 26.3516813),
    }
    rows["both changes"] = tuple(
        a + b for a, b in zip(rows["unknown"], rows["scoped"], strict=True)
    )
    return rows


def payback(setup, changes):
    """Number of comparable two-change sets to offset measured install overhead only."""
    saving = changes[0] - changes[1]
    return ceil(max(0, setup[1] - setup[0]) / saving) if saving > 0 else None


def display(rows):
    for task, (control, helper) in rows.items():
        print(f"{task:<28} {control:>11.4f} {helper:>11.4f} {compare(control, helper):>+9.1f}%")


if __name__ == "__main__":
    print(f"{'Task':<28} {'Control (s)':>11} {'Helper (s)':>11} {'Reduction':>10}")
    display(first_trial())
    second = followup_trial()
    display(second)
    sets = payback(second["setup"], second["both changes"])
    print("Change pairs to offset installation alone", sets if sets is not None else "unknown")
