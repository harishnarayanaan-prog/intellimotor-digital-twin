"""Explicit finite-state machine for the simulated 3-phase induction motor."""

from __future__ import annotations

from enum import Enum


class MotorState(str, Enum):
    """Operational lifecycle states of the simulated motor."""

    STOPPED = "STOPPED"
    STARTING = "STARTING"
    RUNNING = "RUNNING"
    STOPPING = "STOPPING"


class InvalidStateTransitionError(Exception):
    """Raised when a requested control command is invalid for the current motor state."""


class MotorStateMachine:
    """Manages valid state transitions: STOPPED -> STARTING -> RUNNING -> STOPPING -> STOPPED."""

    def __init__(self, initial_state: MotorState = MotorState.STOPPED) -> None:
        self._state: MotorState = initial_state
        self._state_elapsed_s: float = 0.0

    @property
    def state(self) -> MotorState:
        return self._state

    @property
    def state_elapsed_s(self) -> float:
        return self._state_elapsed_s

    def request_start(self) -> MotorState:
        """Transition STOPPED -> STARTING; reject invalid states."""
        if self._state != MotorState.STOPPED:
            raise InvalidStateTransitionError(
                f"Cannot start motor while state is {self._state.value}"
            )
        self._state = MotorState.STARTING
        self._state_elapsed_s = 0.0
        return self._state

    def request_stop(self) -> MotorState:
        """Transition STARTING/RUNNING -> STOPPING; reject if already STOPPED or STOPPING."""
        if self._state not in (MotorState.STARTING, MotorState.RUNNING):
            raise InvalidStateTransitionError(
                f"Cannot stop motor while state is {self._state.value}"
            )
        self._state = MotorState.STOPPING
        self._state_elapsed_s = 0.0
        return self._state

    def complete_startup(self) -> MotorState:
        """Internal transition STARTING -> RUNNING once startup ramp finishes."""
        if self._state != MotorState.STARTING:
            raise InvalidStateTransitionError(
                f"Cannot complete startup from {self._state.value}"
            )
        self._state = MotorState.RUNNING
        self._state_elapsed_s = 0.0
        return self._state

    def complete_stop(self) -> MotorState:
        """Internal transition STOPPING -> STOPPED once coast-down reaches 0 rpm."""
        if self._state != MotorState.STOPPING:
            raise InvalidStateTransitionError(
                f"Cannot complete stop from {self._state.value}"
            )
        self._state = MotorState.STOPPED
        self._state_elapsed_s = 0.0
        return self._state

    def force_trip_stop(self) -> MotorState:
        """Protective trip transition from STARTING/RUNNING -> STOPPING."""
        if self._state in (MotorState.STARTING, MotorState.RUNNING):
            self._state = MotorState.STOPPING
            self._state_elapsed_s = 0.0
        return self._state

    def reset(self) -> MotorState:
        """Unconditionally reset state machine to STOPPED."""
        self._state = MotorState.STOPPED
        self._state_elapsed_s = 0.0
        return self._state

    def advance_time(self, dt_s: float) -> None:
        self._state_elapsed_s += dt_s
