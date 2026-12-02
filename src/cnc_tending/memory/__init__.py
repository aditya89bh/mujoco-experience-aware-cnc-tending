"""Persistent experience memory for recovery decisions (Phase 6).

Memory records what recovery did and what happened, and later retrieves
similar experiences to inform action selection. It never executes robot
motion or machine commands: memory policies only propose actions through
the existing ``RecoveryPolicy`` interface, and the independent safety
supervisor keeps final authority.
"""
