#![windows_subsystem = "windows"]
use std::{
    io::{BufRead, BufReader, Write},
    os::windows::process::CommandExt,
    process::{Child, Command, Stdio},
    sync::Mutex,
    time::Duration,
};
use tauri::{menu::MenuBuilder, tray::TrayIconBuilder, Manager, State};

#[link(name = "user32")]
extern "system" {
    fn AllowSetForegroundWindow(pid: u32) -> i32;
}

struct Backend {
    child: Mutex<Child>,
    url: String,
    token: String,
    client: reqwest::Client,
}

#[tauri::command]
async fn request(
    backend: State<'_, Backend>,
    data: serde_json::Value,
) -> Result<serde_json::Value, String> {
    // Pass foreground permission from the chat window to its own action process.
    let pid = backend.child.lock().unwrap().id();
    unsafe {
        AllowSetForegroundWindow(pid);
    }
    backend
        .client
        .post(&backend.url)
        .bearer_auth(&backend.token)
        .json(&data)
        .send()
        .await
        .and_then(|r| r.error_for_status())
        .map_err(|e| e.to_string())?
        .json()
        .await
        .map_err(|e| e.to_string())
}

#[tauri::command]
fn quit_merlin(app: tauri::AppHandle) {
    app.exit(0);
}

fn main() {
    let app = tauri::Builder::default()
        .invoke_handler(tauri::generate_handler![request, quit_merlin])
        .setup(|app| {
            let menu = MenuBuilder::new(app)
                .text("show", "Show MERLIN")
                .text("hide", "Hide")
                .separator()
                .text("quit", "Quit")
                .build()?;
            TrayIconBuilder::new()
                .icon(app.default_window_icon().unwrap().clone())
                .tooltip("MERLIN")
                .menu(&menu)
                .on_menu_event(|app, event| {
                    let window = app.get_webview_window("main").unwrap();
                    match event.id.as_ref() {
                        "show" => {
                            let _ = window.show();
                            let _ = window.set_focus();
                        }
                        "hide" => {
                            let _ = window.hide();
                        }
                        "quit" => app.exit(0),
                        _ => {}
                    }
                })
                .build(app)?;
            let token = uuid::Uuid::new_v4().to_string();
            let runtime = app.path().resource_dir()?.join("bin/app");
            let mut child = Command::new(runtime.join("python.exe"))
                .arg("-B")
                .arg(runtime.join("engine.py"))
                .arg(app.path().app_local_data_dir()?)
                .creation_flags(0x08000000)
                .stdin(Stdio::piped())
                .stdout(Stdio::piped())
                .spawn()?;
            writeln!(child.stdin.as_mut().unwrap(), "{token}")?;
            let mut port = String::new();
            BufReader::new(child.stdout.take().unwrap()).read_line(&mut port)?;
            let port: u16 = port.trim().parse()?;
            app.manage(Backend {
                child: Mutex::new(child),
                token,
                url: format!("http://127.0.0.1:{port}/request"),
                client: reqwest::Client::builder()
                    .no_proxy()
                    .timeout(Duration::from_secs(130))
                    .build()?,
            });
            Ok(())
        })
        .build(tauri::generate_context!())
        .expect("MERLIN startup failed");
    app.run(|app, event| {
        if let tauri::RunEvent::Exit = event {
            let backend = app.state::<Backend>();
            let mut child = backend.child.lock().unwrap();
            drop(child.stdin.take());
            let _ = child.wait();
        }
    });
}
