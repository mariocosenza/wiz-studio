#![cfg_attr(not(debug_assertions), windows_subsystem = "windows")]

use tauri::{
    menu::{Menu, MenuItem, PredefinedMenuItem},
    tray::{MouseButton, MouseButtonState, TrayIconBuilder, TrayIconEvent},
    Manager, WindowEvent,
};
use tauri_plugin_global_shortcut::{Code, GlobalShortcutExt, Modifiers, Shortcut, ShortcutState};

fn post_backend(method: &str, args: serde_json::Value) {
    let url = format!("http://127.0.0.1:8765/api/call/{method}");
    let body = serde_json::json!({ "args": args });
    std::thread::spawn(move || {
        let _ = ureq::post(&url).send_json(body);
    });
}

fn should_minimize_to_tray() -> bool {
    if let Ok(resp) = ureq::get("http://127.0.0.1:8765/api/state").call() {
        if let Ok(val) = resp.into_json::<serde_json::Value>() {
            return val
                .get("minimize_to_tray")
                .and_then(|v| v.as_bool())
                .unwrap_or(true);
        }
    }
    true
}

fn toggle_power_backend() {
    std::thread::spawn(|| {
        let mut current = true;
        if let Ok(resp) = ureq::get("http://127.0.0.1:8765/api/state").call() {
            if let Ok(val) = resp.into_json::<serde_json::Value>() {
                current = val.get("power_on").and_then(|v| v.as_bool()).unwrap_or(true);
            }
        }
        let body = serde_json::json!({ "args": [!current] });
        let _ = ureq::post("http://127.0.0.1:8765/api/call/set_power").send_json(body);
    });
}

fn main() {
    let sc_screen = Shortcut::new(Some(Modifiers::CONTROL | Modifiers::ALT), Code::KeyS);
    let sc_music = Shortcut::new(Some(Modifiers::CONTROL | Modifiers::ALT), Code::KeyM);
    let sc_power = Shortcut::new(Some(Modifiers::CONTROL | Modifiers::ALT), Code::KeyO);

    tauri::Builder::default()
        .plugin(
            tauri_plugin_global_shortcut::Builder::new()
                .with_handler(move |_app, shortcut, event| {
                    if event.state() != ShortcutState::Pressed {
                        return;
                    }
                    if shortcut == &sc_screen {
                        post_backend("set_mode", serde_json::json!(["screen"]));
                    } else if shortcut == &sc_music {
                        post_backend("set_mode", serde_json::json!(["audio"]));
                    } else if shortcut == &sc_power {
                        toggle_power_backend();
                    }
                })
                .build(),
        )
        .on_window_event(|window, event| {
            if let WindowEvent::CloseRequested { api, .. } = event {
                if window.label() == "main" && should_minimize_to_tray() {
                    api.prevent_close();
                    let _ = window.hide();
                }
            }
        })
        .setup(move |app| {
            let _ = app.global_shortcut().register(sc_screen);
            let _ = app.global_shortcut().register(sc_music);
            let _ = app.global_shortcut().register(sc_power);

            let show_i = MenuItem::with_id(app, "show", "Apri WiZ Studio", true, None::<&str>)?;
            let pow_i = MenuItem::with_id(app, "power", "Accendi / Spegni Luci", true, None::<&str>)?;
            let sep1 = PredefinedMenuItem::separator(app)?;
            let nl_i = MenuItem::with_id(app, "normal", "Luce Normale (4500K)", true, None::<&str>)?;
            let scr_i = MenuItem::with_id(app, "screen", "Sync Schermo", true, None::<&str>)?;
            let mus_i = MenuItem::with_id(app, "audio", "Sync Musica", true, None::<&str>)?;
            let cine_i = MenuItem::with_id(app, "backlight", "Backlight Cinema", true, None::<&str>)?;
            let sep2 = PredefinedMenuItem::separator(app)?;
            let rel_i = MenuItem::with_id(app, "release", "Rilascia Controllo a WiZ", true, None::<&str>)?;
            let quit_i = MenuItem::with_id(app, "quit", "Esci Completamente", true, None::<&str>)?;
            let menu = Menu::with_items(
                app,
                &[&show_i, &pow_i, &sep1, &nl_i, &scr_i, &mus_i, &cine_i, &sep2, &rel_i, &quit_i],
            )?;

            TrayIconBuilder::new()
                .icon(app.default_window_icon().unwrap().clone())
                .tooltip("WiZ Studio")
                .menu(&menu)
                .show_menu_on_left_click(false)
                .on_tray_icon_event(|tray, event| {
                    if let TrayIconEvent::Click {
                        button: MouseButton::Left,
                        button_state: MouseButtonState::Up,
                        ..
                    } = event
                    {
                        if let Some(w) = tray.app_handle().get_webview_window("main") {
                            let _ = w.show();
                            let _ = w.unminimize();
                            let _ = w.set_focus();
                        }
                    }
                })
                .on_menu_event(|app, event| match event.id().as_ref() {
                    "show" => {
                        if let Some(w) = app.get_webview_window("main") {
                            let _ = w.show();
                            let _ = w.unminimize();
                            let _ = w.set_focus();
                        }
                    }
                    "power" => toggle_power_backend(),
                    "normal" => post_backend("set_normal_light", serde_json::json!([4500, 90, 0])),
                    "screen" => post_backend("set_mode", serde_json::json!(["screen"])),
                    "audio" => post_backend("set_mode", serde_json::json!(["audio"])),
                    "backlight" => {
                        post_backend("set_screen_options", serde_json::json!([{ "backlight_immersivo": true }]));
                        post_backend("set_mode", serde_json::json!(["screen"]));
                    }
                    "release" => post_backend("toggle_release", serde_json::json!([])),
                    "quit" => app.exit(0),
                    _ => {}
                })
                .build(app)?;

            Ok(())
        })
        .run(tauri::generate_context!())
        .expect("error while running WiZ Studio Tauri application");
}
