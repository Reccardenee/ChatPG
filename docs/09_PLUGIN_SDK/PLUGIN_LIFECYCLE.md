# Plugin Lifecycle

## States
1. **Discovered** — plugin found in plugins directory.
2. **Initialized** — `initialize()` called, dependencies resolved.
3. **Active** — hooks are called during operation.
4. **Shutdown** — `shutdown()` called on engine stop.

## Discovery
Plugins are loaded from `plugins/` directory. Each plugin is a Python package or single module.
