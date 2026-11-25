import pytest

from farmbot.config import Config, load_config, save_config
from farmbot.form import apply_form, form_values


def test_missing_strategy_defaults_to_existing(tmp_path):
    path = tmp_path / "settings.toml"
    path.write_text('[upgrade]\nenabled = true\n', encoding='utf-8')
    assert load_config(path).upgrade.strategy == 'existing'


def test_invalid_strategy_is_rejected():
    config = Config()
    config.upgrade.strategy = 'unknown'
    with pytest.raises(ValueError, match='upgrade.strategy'):
        config.validate()


@pytest.mark.parametrize('strategy', ['existing', 'strategic_rush'])
def test_strategy_round_trip_preserves_custom_settings(tmp_path, strategy):
    config = Config()
    config.upgrade.strategy = strategy
    config.upgrade.order.reverse()
    config.upgrade.only = ['Cannon']
    config.upgrade.heroes = False
    path = tmp_path / 'settings.toml'
    save_config(config, path)
    loaded = load_config(path)
    assert loaded.upgrade.strategy == strategy
    assert loaded.upgrade.order == config.upgrade.order
    assert loaded.upgrade.only == ['Cannon']
    assert loaded.upgrade.heroes is False


def test_strategy_is_preserved_through_gui_form():
    config = Config()
    form = form_values(config)
    form['upgrade.strategy'] = 'strategic_rush'
    apply_form(config, form)
    assert config.upgrade.strategy == 'strategic_rush'
    assert form_values(config)['upgrade.strategy'] == 'strategic_rush'


def test_strategy_controls_real_upgrade_card(monkeypatch, tmp_path):
    from farmbot import gui
    from test_gui_queue import isolate_gui

    isolate_gui(monkeypatch, tmp_path)
    config = Config()
    config.bot.check_updates = False
    config.upgrade.enabled = True
    save_config(config, tmp_path / 'settings.toml')
    app = gui.create_app()
    window = gui.FarmbotWindow(str(tmp_path / 'settings.toml'))
    try:
        window.show_page('Home village', 'upgrades')
        app.processEvents()
        strategy = window.bindings['upgrade.strategy']
        order = window.bindings['upgrade.order']
        kind = window.bindings['upgrade.first']
        assert strategy.get() == 'existing'
        assert all(w.isEnabled() for w in order.widgets + kind.widgets)
        original_order = order.get()
        strategy.set('strategic_rush')
        window._changed(save=False)
        assert window.collect()['upgrade.strategy'] == 'strategic_rush'
        assert all(not w.isEnabled() for w in order.widgets + kind.widgets)
        for path in ('upgrade.pets', 'upgrade.heroes', 'upgrade.lab', 'upgrade.buildings',
                     'upgrade.only', 'upgrade.research_only'):
            assert all(w.isEnabled() for w in window.bindings[path].widgets), path
        strategy.set('existing')
        window._changed(save=False)
        assert order.get() == original_order
        assert all(w.isEnabled() for w in order.widgets + kind.widgets)
    finally:
        window._closing = True
        window.close()
        app.processEvents()
