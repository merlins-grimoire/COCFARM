import pytest

from farmbot.config import Config, load_config, save_config
from farmbot.form import apply_form, form_values


def test_missing_builder_strategy_defaults_to_existing(tmp_path):
    path = tmp_path / 'settings.toml'
    path.write_text('[builder]\nupgrade = true\n', encoding='utf-8')
    assert load_config(path).builder.upgrade_strategy == 'existing'


def test_invalid_builder_strategy_is_rejected():
    config = Config()
    config.builder.upgrade_strategy = 'unknown'
    with pytest.raises(ValueError, match='builder.upgrade_strategy'):
        config.validate()


@pytest.mark.parametrize('strategy', ['existing', 'bob'])
def test_builder_strategy_round_trip_preserves_choices(tmp_path, strategy):
    config = Config()
    config.builder.upgrade_strategy = strategy
    config.builder.upgrade_order.reverse()
    config.builder.upgrade_first = 'army'
    config.builder.upgrade_heroes = False
    path = tmp_path / 'settings.toml'
    save_config(config, path)
    loaded = load_config(path)
    assert loaded.builder.upgrade_strategy == strategy
    assert loaded.builder.upgrade_order == config.builder.upgrade_order
    assert loaded.builder.upgrade_first == 'army'
    assert loaded.builder.upgrade_heroes is False


def test_builder_strategy_form_round_trip():
    config = Config()
    form = form_values(config)
    form['builder.upgrade_strategy'] = 'bob'
    apply_form(config, form)
    assert form_values(config)['builder.upgrade_strategy'] == 'bob'


def test_bob_controls_real_upgrade_card(monkeypatch, tmp_path):
    from farmbot import gui
    from test_gui_queue import isolate_gui

    isolate_gui(monkeypatch, tmp_path)
    config = Config()
    config.bot.check_updates = False
    config.builder.upgrade = True
    save_config(config, tmp_path / 'settings.toml')
    app = gui.create_app()
    window = gui.FarmbotWindow(str(tmp_path / 'settings.toml'))
    try:
        window.show_page('Builder base', 'upgrades')
        app.processEvents()
        strategy = window.bindings['builder.upgrade_strategy']
        order = window.bindings['builder.upgrade_order']
        kind = window.bindings['builder.upgrade_first']
        assert strategy.get() == 'existing'
        assert all(w.isEnabled() for w in order.widgets + kind.widgets)
        original_order = order.get()
        strategy.set('bob')
        window._changed(save=False)
        assert window.collect()['builder.upgrade_strategy'] == 'bob'
        assert all(not w.isEnabled() for w in order.widgets + kind.widgets)
        for path in ('builder.upgrade_heroes', 'builder.upgrade_lab', 'builder.upgrade_buildings'):
            assert all(w.isEnabled() for w in window.bindings[path].widgets), path
        strategy.set('existing')
        window._changed(save=False)
        assert order.get() == original_order
        assert all(w.isEnabled() for w in order.widgets + kind.widgets)
    finally:
        window._closing = True
        window.close()
        app.processEvents()
