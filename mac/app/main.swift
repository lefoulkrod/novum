// The Mac app of novum: a window, and a small Linux without a window that novum runs in.
import Cocoa
import Virtualization
import WebKit

let page = Bundle.main.object(forInfoDictionaryKey: "NovumPage") as? Int ?? 4100       // the page of novum. The views are 9 above it, signing in 10 and Secrets 11
let ports = [page, page + 9, page + 10, page + 11]
let ollama = 11434
let gigabyte: UInt64 = 1 << 30

func fail(_ what: String) -> Never {
    let alert = NSAlert()
    alert.messageText = "Novum cannot go on"
    alert.informativeText = what
    alert.runModal()
    exit(1)
}

/// The small Linux. It has a disk that comes with the app and is never written to, and one that keeps what the agent makes.
final class Linux: NSObject, VZVirtualMachineDelegate, VZVirtioSocketListenerDelegate {
    private let machine: VZVirtualMachine
    private let memory: UInt64
    private let listener = VZVirtioSocketListener()
    private var ended: () -> Void = {}

    init(files: URL, data: URL, log: URL) throws {
        if !FileManager.default.fileExists(atPath: data.path) {
            guard FileManager.default.createFile(atPath: data.path, contents: nil) else { fail("It cannot make the file \(data.path).") }
            try FileHandle(forWritingTo: data).truncate(atOffset: 64 * gigabyte)        // takes only what is used
        }
        // It takes from the Mac only what it uses, up to half of what the Mac has, but gives nothing back until it stops.
        // So the settings of the kernel below, and /sbin/start, keep it from using memory without a need
        memory = min(max(ProcessInfo.processInfo.physicalMemory / 2, 2 * gigabyte), 8 * gigabyte)

        let start = VZLinuxBootLoader(kernelURL: files.appending(path: "kernel"))
        start.initialRamdiskURL = files.appending(path: "first.gz")
        start.commandLine = "console=hvc0 quiet panic=1 init_on_alloc=0 transparent_hugepage=never page=\(page)"

        let c = VZVirtualMachineConfiguration()
        c.bootLoader = start
        c.cpuCount = max(2, ProcessInfo.processInfo.activeProcessorCount / 2)
        c.memorySize = memory
        c.storageDevices = [
            VZVirtioBlockDeviceConfiguration(attachment: try VZDiskImageStorageDeviceAttachment(url: files.appending(path: "system.img"), readOnly: true)),
            VZVirtioBlockDeviceConfiguration(attachment: try VZDiskImageStorageDeviceAttachment(url: data, readOnly: false)),
        ]
        let network = VZVirtioNetworkDeviceConfiguration()
        network.attachment = VZNATNetworkDeviceAttachment()
        c.networkDevices = [network]
        c.socketDevices = [VZVirtioSocketDeviceConfiguration()]
        c.entropyDevices = [VZVirtioEntropyDeviceConfiguration()]
        let console = VZVirtioConsoleDeviceSerialPortConfiguration()
        console.attachment = try VZFileSerialPortAttachment(url: log, append: false)
        c.serialPorts = [console]
        try c.validate()
        machine = VZVirtualMachine(configuration: c)
        super.init()
        machine.delegate = self
    }

    func start(ended: @escaping () -> Void) {
        self.ended = ended
        machine.start { if case .failure(let error) = $0 { fail("Its Linux did not start. \(error.localizedDescription)") } }
    }

    /// Asks Linux to stop everything and turn itself off
    func stop() { ask("stop") }

    /// Sets the clock of Linux, which stood still while the Mac slept
    func setClock() { ask("clock \(Int(Date().timeIntervalSince1970))") }

    private func ask(_ line: String) {
        connect(1) { connection in
            guard let connection else { return }
            Thread.detachNewThread {
                let file = FileHandle(fileDescriptor: connection.fileDescriptor, closeOnDealloc: false)
                try? file.write(contentsOf: Data((line + "\n").utf8))
                _ = try? file.readToEnd()
                DispatchQueue.main.async { connection.close() }
            }
        }
    }

    func connect(_ port: Int, _ done: @escaping (VZVirtioSocketConnection?) -> Void) {
        guard let socket = machine.socketDevices.first as? VZVirtioSocketDevice else { return done(nil) }
        socket.connect(toPort: UInt32(port)) { done(try? $0.get()) }
    }

    /// Lets novum reach Ollama on this Mac, and nothing else that listens only for the Mac itself
    func offerOllama() {
        listener.delegate = self
        (machine.socketDevices.first as? VZVirtioSocketDevice)?.setSocketListener(listener, forPort: UInt32(ollama))
    }

    func listener(_ listener: VZVirtioSocketListener, shouldAcceptNewConnection connection: VZVirtioSocketConnection, from device: VZVirtioSocketDevice) -> Bool {
        let client = socket(AF_INET, SOCK_STREAM, 0)
        guard withAddress(ollama, { Darwin.connect(client, $0, $1) }) == 0 else { close(client); return false }
        join(client, connection)
        return true
    }

    func guestDidStop(_ machine: VZVirtualMachine) { ended() }
    func virtualMachine(_ machine: VZVirtualMachine, didStopWithError error: Error) { ended() }
}

/// Passes on what comes to a port of this Mac to the same port in Linux. Only this Mac can reach it.
func forward(_ port: Int, to linux: Linux) {
    let listener = socket(AF_INET, SOCK_STREAM, 0)
    var yes: Int32 = 1
    setsockopt(listener, SOL_SOCKET, SO_REUSEADDR, &yes, 4)
    let bound = withAddress(port) { bind(listener, $0, $1) }
    guard bound == 0, listen(listener, 64) == 0 else { fail("Another program uses port \(port) of this Mac. It may be a Novum that runs in Docker. Stop it, and open Novum again.") }
    Thread.detachNewThread {
        while true {
            let client = accept(listener, nil, nil)
            guard client >= 0 else { continue }
            DispatchQueue.main.async {
                linux.connect(port) { connection in
                    guard let connection else { close(client); return }
                    join(client, connection)
                }
            }
        }
    }
}

/// Calls something with the address of a port of this Mac
func withAddress(_ port: Int, _ use: (UnsafePointer<sockaddr>, socklen_t) -> Int32) -> Int32 {
    var address = sockaddr_in()
    address.sin_family = sa_family_t(AF_INET)
    address.sin_port = in_port_t(port).bigEndian
    address.sin_addr.s_addr = inet_addr("127.0.0.1")
    return withUnsafePointer(to: &address) { $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { use($0, socklen_t(MemoryLayout<sockaddr_in>.size)) } }
}

/// Passes on what comes from each side to the other, until both have ended
func join(_ client: Int32, _ connection: VZVirtioSocketConnection) {
    let guest = connection.fileDescriptor, both = DispatchGroup()
    for (from, to) in [(client, guest), (guest, client)] {
        both.enter()
        Thread.detachNewThread { copy(from, to); shutdown(to, SHUT_WR); both.leave() }
    }
    both.notify(queue: .main) { close(client); connection.close() }
}

func copy(_ from: Int32, _ to: Int32) {
    var buffer = [UInt8](repeating: 0, count: 65536)
    while true {
        let n = read(from, &buffer, buffer.count)
        if n <= 0 { return }
        var sent = 0
        while sent < n {
            let w = buffer.withUnsafeBytes { write(to, $0.baseAddress! + sent, n - sent) }
            if w <= 0 { return }
            sent += w
        }
    }
}

final class App: NSObject, NSApplicationDelegate, NSWindowDelegate, WKNavigationDelegate, WKUIDelegate, WKDownloadDelegate {
    private var linux: Linux!
    private var windows: [NSWindow] = []
    private let began = Date()
    private var stopping = false

    func applicationDidFinishLaunching(_ notification: Notification) {
        let files = Bundle.main.resourceURL!.appending(path: "linux")
        let home = URL.applicationSupportDirectory.appending(path: Bundle.main.object(forInfoDictionaryKey: "CFBundleName") as! String)
        do {
            try FileManager.default.createDirectory(at: home, withIntermediateDirectories: true)
            linux = try Linux(files: files, data: home.appending(path: "data.img"), log: home.appending(path: "linux.log"))
        } catch { fail("\(error.localizedDescription)") }
        linux.start { [self] in
            guard stopping else { fail("Its Linux stopped. Open Novum again. What you and your agent made is kept.") }
            NSApp.reply(toApplicationShouldTerminate: true)
        }
        linux.offerOllama()
        NSWorkspace.shared.notificationCenter.addObserver(forName: NSWorkspace.didWakeNotification, object: nil, queue: .main) { [self] _ in linux.setClock() }
        ports.forEach { forward($0, to: linux) }

        let view = open(WKWebViewConfiguration(), title: "Novum", size: NSSize(width: 1280, height: 820))
        view.loadHTMLString("<style>body{font:15px system-ui;display:grid;place-items:center;height:100vh;margin:0;color:#888;color-scheme:light dark}</style>Starting Novum…", baseURL: nil)
        waitForPage(view)
        lookForUpdate()
    }

    private func waitForPage(_ view: WKWebView) {
        var request = URLRequest(url: URL(string: "http://localhost:\(page)/")!, timeoutInterval: 2)
        request.cachePolicy = .reloadIgnoringLocalCacheData
        URLSession.shared.dataTask(with: request) { [self] _, response, _ in
            DispatchQueue.main.async { [self] in
                if (response as? HTTPURLResponse)?.statusCode == 200 {
                    NSLog("novum: the page answered after %.1f seconds", Date().timeIntervalSince(began))
                    view.load(request)
                } else { DispatchQueue.main.asyncAfter(deadline: .now() + 0.25) { self.waitForPage(view) } }
            }
        }.resume()
    }

    /// Says so when GitHub has a newer version, which is a release with a tag such as v0.1.0. An update replaces the app, and what the agent made is not in the app
    private func lookForUpdate() {
        guard let this = Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String else { return }
        URLSession.shared.dataTask(with: URL(string: "https://api.github.com/repos/lefoulkrod/novum/releases/latest")!) { data, _, _ in
            guard let data, let release = try? JSONSerialization.jsonObject(with: data) as? [String: Any], let tag = release["tag_name"] as? String,
                  tag.hasPrefix("v"), tag.dropFirst().compare(this, options: .numeric) == .orderedDescending else { return }
            DispatchQueue.main.async {
                let alert = NSAlert()
                alert.messageText = "Novum \(tag.dropFirst()) is out"
                alert.informativeText = "You have \(this). Download the new one, quit Novum and put it in Applications in place of this one. What you and your agent made is kept."
                alert.addButton(withTitle: "Download")
                alert.addButton(withTitle: "Later")
                if alert.runModal() == .alertFirstButtonReturn { NSWorkspace.shared.open(URL(string: "https://github.com/lefoulkrod/novum/releases/tag/\(tag)")!) }
            }
        }.resume()
    }

    private func open(_ configuration: WKWebViewConfiguration, title: String, size: NSSize) -> WKWebView {
        let window = NSWindow(contentRect: NSRect(origin: .zero, size: size), styleMask: [.titled, .closable, .miniaturizable, .resizable], backing: .buffered, defer: false)
        let view = WKWebView(frame: .zero, configuration: configuration)
        view.navigationDelegate = self
        view.uiDelegate = self
        window.title = title
        window.contentView = view
        window.isReleasedWhenClosed = false
        window.delegate = self
        window.center()
        window.makeKeyAndOrderFront(nil)
        windows.append(window)
        NSApp.activate()
        return view
    }

    // A new window of novum, such as Secrets, opens here. Everything else opens in the browser of the user
    func webView(_ view: WKWebView, createWebViewWith configuration: WKWebViewConfiguration, for action: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        guard let url = action.request.url else { return nil }
        guard ["localhost", "127.0.0.1"].contains(url.host()) || url.absoluteString == "about:blank" else { NSWorkspace.shared.open(url); return nil }
        return open(configuration, title: "Novum", size: NSSize(width: windowFeatures.width?.doubleValue ?? 900, height: windowFeatures.height?.doubleValue ?? 700))
    }

    // What a browser does for a page, and a window of an app does not by itself: choose files, show messages and save downloads
    func webView(_ view: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters, initiatedByFrame frame: WKFrameInfo, completionHandler done: @escaping ([URL]?) -> Void) {
        let panel = NSOpenPanel()
        panel.allowsMultipleSelection = parameters.allowsMultipleSelection
        panel.canChooseDirectories = parameters.allowsDirectories
        panel.begin { done($0 == .OK ? panel.urls : nil) }
    }

    func webView(_ view: WKWebView, runJavaScriptAlertPanelWithMessage message: String, initiatedByFrame frame: WKFrameInfo, completionHandler done: @escaping () -> Void) {
        let alert = NSAlert()
        alert.messageText = message
        alert.runModal()
        done()
    }

    func webView(_ view: WKWebView, runJavaScriptConfirmPanelWithMessage message: String, initiatedByFrame frame: WKFrameInfo, completionHandler done: @escaping (Bool) -> Void) {
        let alert = NSAlert()
        alert.messageText = message
        alert.addButton(withTitle: "OK")
        alert.addButton(withTitle: "Cancel")
        done(alert.runModal() == .alertFirstButtonReturn)
    }

    func webView(_ view: WKWebView, decidePolicyFor action: WKNavigationAction, decisionHandler decide: @escaping (WKNavigationActionPolicy) -> Void) { decide(action.shouldPerformDownload ? .download : .allow) }
    func webView(_ view: WKWebView, decidePolicyFor response: WKNavigationResponse, decisionHandler decide: @escaping (WKNavigationResponsePolicy) -> Void) { decide(response.canShowMIMEType ? .allow : .download) }
    func webView(_ view: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) { download.delegate = self }
    func webView(_ view: WKWebView, navigationResponse: WKNavigationResponse, didBecome download: WKDownload) { download.delegate = self }

    func download(_ download: WKDownload, decideDestinationUsing response: URLResponse, suggestedFilename name: String, completionHandler done: @escaping (URL?) -> Void) {
        let panel = NSSavePanel()
        panel.nameFieldStringValue = name
        panel.begin { answer in
            if answer == .OK, let url = panel.url { try? FileManager.default.removeItem(at: url) }      // the panel asked before replacing it
            done(answer == .OK ? panel.url : nil)
        }
    }

    func webViewDidClose(_ view: WKWebView) { view.window?.close() }
    func windowWillClose(_ notification: Notification) { windows.removeAll { $0 === notification.object as? NSWindow } }
    func applicationShouldTerminateAfterLastWindowClosed(_ app: NSApplication) -> Bool { true }

    func applicationShouldTerminate(_ app: NSApplication) -> NSApplication.TerminateReply {
        stopping = true
        linux.stop()
        DispatchQueue.main.asyncAfter(deadline: .now() + 20) { NSApp.reply(toApplicationShouldTerminate: true) }
        return .terminateLater
    }
}

func menu() -> NSMenu {
    let bar = NSMenu()
    func add(_ title: String, _ items: [(String, String, String)]) {
        let item = NSMenuItem(), menu = NSMenu(title: title)
        items.forEach { menu.addItem(withTitle: $0.0, action: Selector(($0.1)), keyEquivalent: $0.2) }
        item.submenu = menu
        bar.addItem(item)
    }
    add("Novum", [("About Novum", "orderFrontStandardAboutPanel:", ""), ("Hide Novum", "hide:", "h"), ("Quit Novum", "terminate:", "q")])
    add("Edit", [("Undo", "undo:", "z"), ("Redo", "redo:", "Z"), ("Cut", "cut:", "x"), ("Copy", "copy:", "c"), ("Paste", "paste:", "v"), ("Select All", "selectAll:", "a")])
    add("View", [("Reload", "reload:", "r")])
    add("Window", [("Minimize", "performMiniaturize:", "m"), ("Close", "performClose:", "w")])
    return bar
}

signal(SIGPIPE, SIG_IGN)
let app = NSApplication.shared, delegate = App()
app.setActivationPolicy(.regular)
app.mainMenu = menu()
app.delegate = delegate
app.run()
