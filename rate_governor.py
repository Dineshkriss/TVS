"""
rate_governor.py — The Valve of TVS

A three-state machine that controls the allowed flood rate:

  RAMPING        — target healthy, rate increases each cycle
  AT_THRESHOLD   — degradation detected, rate is frozen
  REDUCING       — sustained breach, rate is stepped down to let target recover

State transitions are triggered by the result dict from ThresholdEvaluator.update().

Why a state machine?
  The closed-loop adaptive tuning paper (Task 1C) showed that open-loop
  rate control produces steady-state error. A state machine with explicit
  transition conditions eliminates that by having clear, documented behaviour
  for every possible system condition.

Thread safety:
  allowed_rate and state are read by the FastAPI server thread and written
  by the control loop thread. All mutations go through a threading.Lock.
"""

import threading
import logging
from enum import Enum

logger = logging.getLogger(__name__)


class State(str, Enum):
    RAMPING       = "RAMPING"
    AT_THRESHOLD  = "AT_THRESHOLD"
    REDUCING      = "REDUCING"


class RateGovernor:
    """
    Controls the allowed flood rate based on evaluator decisions.

    Usage:
        governor = RateGovernor(config)
        governor.apply(evaluator_result)   # call each control cycle
        rate = governor.allowed_rate       # read from API / adapters
    """

    def __init__(self, config: dict):
        rate_cfg = config["rate"]
        self._lock = threading.Lock()

        # Configuration
        self._max_rps    = rate_cfg["max_rps"]
        self._step_up    = rate_cfg["step_up"]
        self._step_down  = rate_cfg["step_down"]
        self._initial    = rate_cfg["initial_rps"]

        # State
        self._rate  = float(self._initial)
        self._state = State.RAMPING

        # Cycle counters for hysteresis (prevents thrashing)
        self._breach_streak   = 0   # consecutive cycles above threshold
        self._recovery_streak = 0   # consecutive cycles back below threshold

        # How many breached cycles before we start REDUCING
        self._breach_limit    = 3
        # How many healthy cycles before we go back to RAMPING from REDUCING
        self._recovery_limit  = 5

        # Manual override
        self._manual_rate: float | None = None
        self._mode = config.get("mode", "auto")

        logger.info(
            "[GOVERNOR] Initialized — mode=%s initial_rate=%.0f max=%.0f",
            self._mode, self._rate, self._max_rps,
        )

    # ─────────────────────────────────────────────────────────────────────────
    # Public API (thread-safe)
    # ─────────────────────────────────────────────────────────────────────────

    @property
    def allowed_rate(self) -> float:
        """Current allowed requests-per-second for flood tools."""
        with self._lock:
            if self._mode == "manual" and self._manual_rate is not None:
                return self._manual_rate
            return self._rate

    @property
    def state(self) -> State:
        """Current governor state."""
        with self._lock:
            if self._mode == "manual":
                return State.AT_THRESHOLD   # Manual override always locks rate
            return self._state

    def apply(self, evaluation: dict):
        """
        Apply one control cycle based on the evaluator's breach decision.

        Args:
            evaluation: dict returned by ThresholdEvaluator.update()
        """
        if self._mode == "manual":
            return  # Manual mode — governor does nothing automatically

        with self._lock:
            breached = evaluation["breached"]
            self._tick(breached)

    def set_manual_rate(self, rate: float):
        """Lock the rate manually. Sets mode to 'manual'."""
        with self._lock:
            self._mode = "manual"
            self._manual_rate = max(0.0, min(rate, self._max_rps))
            logger.warning(
                "[GOVERNOR] MANUAL OVERRIDE — rate locked to %.0f RPS",
                self._manual_rate,
            )

    def release_manual(self):
        """Release manual override and return to auto mode."""
        with self._lock:
            self._mode         = "auto"
            self._manual_rate  = None
            self._state        = State.RAMPING
            self._breach_streak   = 0
            self._recovery_streak = 0
            logger.info("[GOVERNOR] Manual override released — returning to AUTO")

    def snapshot(self) -> dict:
        """Full state snapshot for the /status API endpoint."""
        with self._lock:
            # Read internal fields directly — do NOT call self.state or
            # self.allowed_rate here because those properties also acquire
            # _lock, causing a deadlock (Python's threading.Lock is not
            # re-entrant).
            if self._mode == "manual" and self._manual_rate is not None:
                effective_rate  = self._manual_rate
                effective_state = State.AT_THRESHOLD.value
            else:
                effective_rate  = self._rate
                effective_state = self._state.value

            return {
                "state":           effective_state,
                "allowed_rate":    effective_rate,
                "mode":            self._mode,
                "breach_streak":   self._breach_streak,
                "recovery_streak": self._recovery_streak,
            }

    # ─────────────────────────────────────────────────────────────────────────
    # Internal state machine (must be called with _lock held)
    # ─────────────────────────────────────────────────────────────────────────

    def _tick(self, breached: bool):
        """
        Advance the state machine by one cycle.

        State transitions:
          RAMPING  + healthy  → RAMPING  (rate += step_up)
          RAMPING  + breached → AT_THRESHOLD
          AT_THRESHOLD + breached streak > limit → REDUCING
          AT_THRESHOLD + healthy → RAMPING
          REDUCING + healthy streak > limit → RAMPING
          REDUCING + breached  → stay REDUCING (rate -= step_down)
        """
        if self._state == State.RAMPING:
            if not breached:
                # Still healthy — ramp up, respect ceiling
                new_rate = self._rate + self._step_up
                self._rate = min(new_rate, self._max_rps)
                self._breach_streak = 0
                logger.info(
                    "[GOVERNOR] RAMPING  → rate=%.0f RPS", self._rate
                )
            else:
                # First breach — freeze at current rate
                self._state = State.AT_THRESHOLD
                self._breach_streak = 1
                self._recovery_streak = 0
                logger.warning(
                    "[GOVERNOR] RAMPING → AT_THRESHOLD  rate=%.0f RPS frozen",
                    self._rate,
                )

        elif self._state == State.AT_THRESHOLD:
            if breached:
                self._breach_streak += 1
                logger.warning(
                    "[GOVERNOR] AT_THRESHOLD — breach_streak=%d",
                    self._breach_streak,
                )
                if self._breach_streak >= self._breach_limit:
                    # Sustained breach — start reducing
                    self._state = State.REDUCING
                    self._recovery_streak = 0
                    logger.warning("[GOVERNOR] AT_THRESHOLD → REDUCING")
            else:
                # System recovered — go back to ramping
                self._state = State.RAMPING
                self._breach_streak   = 0
                self._recovery_streak = 0
                logger.info("[GOVERNOR] AT_THRESHOLD → RAMPING (recovery)")

        elif self._state == State.REDUCING:
            if breached:
                # Still over threshold — keep reducing
                new_rate = self._rate - self._step_down
                self._rate = max(new_rate, 0.0)
                self._recovery_streak = 0
                logger.warning(
                    "[GOVERNOR] REDUCING  → rate=%.0f RPS", self._rate
                )
            else:
                # Target is recovering
                self._recovery_streak += 1
                logger.info(
                    "[GOVERNOR] REDUCING — recovery_streak=%d",
                    self._recovery_streak,
                )
                if self._recovery_streak >= self._recovery_limit:
                    # Fully recovered — resume ramping
                    self._state = State.RAMPING
                    self._breach_streak   = 0
                    self._recovery_streak = 0
                    logger.info("[GOVERNOR] REDUCING → RAMPING (fully recovered)")
