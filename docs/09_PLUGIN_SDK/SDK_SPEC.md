# Plugin SDK Specification

## Status
Planned (Phase 3).

## Goals
Allow custom:
- memory systems
- tools
- voice providers
- model providers

## Interface

```python
class Plugin:
    name: str

    def initialize(self):
        pass

    def shutdown(self):
        pass
```

## Hooks

```python
before_prompt(context)
after_prompt(context, prompt)
before_generation(context, messages)
after_generation(context, response)
memory_created(memory)
```
