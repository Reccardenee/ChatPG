# API Specification (example)

## Create Character

POST /characters

## Import Character

POST /characters/import

## Get Character

GET /characters/{id}

## Chat

POST /chat

Request:

```json
{
  "character_id":"123",
  "message":"Hello"
}
```

Response:

```json
{
  "message":"Greetings.",
  "emotion":"neutral",
  "intent":"greeting"
}
```

## Memories

GET /memories
POST /memories
DELETE /memories/{id}

## Sessions

POST /sessions
GET /sessions/{id}
DELETE /sessions/{id}

## Providers

GET /providers

Returns supported model backends.
