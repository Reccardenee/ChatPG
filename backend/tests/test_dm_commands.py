from app.services.dm_commands import dm_parser


def test_normal_message_not_command():
    result = dm_parser.parse("hello there")
    assert result is None


def test_act_command():
    result = dm_parser.parse("/act Guard draws sword")
    assert result is not None
    assert result.type == "npc_act"
    assert result.target_npc == "Guard"
    assert result.content == "draws sword"


def test_act_missing_args():
    result = dm_parser.parse("/act")
    assert result.type == "error"


def test_say_command():
    result = dm_parser.parse("/say Guard Hello there")
    assert result.type == "npc_say"
    assert result.target_npc == "Guard"
    assert result.content == "Hello there"


def test_narrate_command():
    result = dm_parser.parse("/narrate The wind howls")
    assert result.type == "narrate"
    assert result.content == "The wind howls"


def test_narrate_no_args():
    result = dm_parser.parse("/narrate")
    assert result.type == "error"


def test_ooc_command():
    result = dm_parser.parse("/ooc This is a test")
    assert result.type == "ooc"
    assert result.content == "This is a test"


def test_retry_command():
    result = dm_parser.parse("/retry")
    assert result.type == "retry"


def test_scene_set_command():
    result = dm_parser.parse('/scene set Tavern "A cozy place"')
    assert result.type == "scene"
    assert result.content == "Tavern"


def test_scene_no_subcommand():
    result = dm_parser.parse("/scene")
    assert result.type == "error"


def test_inject_command():
    result = dm_parser.parse("/inject The key is hidden")
    assert result.type == "inject"
    assert result.content == "The key is hidden"


def test_strictness_command():
    result = dm_parser.parse("/strictness 3")
    assert result.type == "strictness"
    assert result.metadata["level"] == 3


def test_strictness_invalid():
    result = dm_parser.parse("/strictness 99")
    assert result.type == "error"


def test_character_command():
    result = dm_parser.parse('/character abc-123 {"alignment": "Evil"}')
    assert result.type == "character"
    assert result.target_npc == "abc-123"


def test_help_command():
    result = dm_parser.parse("/help")
    assert result.type == "help"
    assert "Available DM commands" in result.content


def test_unknown_command():
    result = dm_parser.parse("/foobar")
    assert result.type == "error"


def test_scene_set_quoted_name():
    result = dm_parser.parse('/scene set "Dark Forest" A spooky place')
    assert result.content == "Dark Forest"
    assert result.metadata["description"] == "A spooky place"


def test_scene_set_without_name():
    assert dm_parser.parse("/scene set").type == "error"
