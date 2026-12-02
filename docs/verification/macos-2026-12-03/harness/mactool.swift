// mactool: window lookup, screenshots and synthetic input for one process.
//   mactool perms
//   mactool windows <pid>                 -> "<id> <x> <y> <w> <h> <title>" per on-screen window
//   mactool key <pid> <combo>...          -> e.g. cmd+p escape return down pagedown home end
//   mactool type <pid> <text> [delay_ms]
//   mactool scroll <pid> <x> <y> <lines> [mods]   (global coordinates, lines>0 = up)
import Foundation
import CoreGraphics
import AppKit

let codes: [String: CGKeyCode] = [
  "a":0,"s":1,"d":2,"f":3,"h":4,"g":5,"z":6,"x":7,"c":8,"v":9,"b":11,"q":12,"w":13,"e":14,"r":15,
  "y":16,"t":17,"1":18,"2":19,"3":20,"4":21,"6":22,"5":23,"equals":24,"=":24,"9":25,"7":26,"minus":27,"-":27,
  "8":28,"0":29,"]":30,"o":31,"u":32,"[":33,"i":34,"p":35,"return":36,"enter":36,"l":37,"j":38,"'":39,
  "k":40,";":41,"\\":42,",":43,"/":44,"n":45,"m":46,".":47,"tab":48,"space":49," ":49,"`":50,
  "backspace":51,"escape":53,"home":115,"pageup":116,"page_up":116,"end":119,"pagedown":121,"page_down":121,
  "left":123,"right":124,"down":125,"up":126]
let modFlags: [String: CGEventFlags] = ["cmd":.maskCommand,"super":.maskCommand,"shift":.maskShift,
  "alt":.maskAlternate,"option":.maskAlternate,"ctrl":.maskControl,"control":.maskControl]

func post(_ e: CGEvent, _ pid: pid_t) { e.postToPid(pid); usleep(15_000) }

func key(_ pid: pid_t, _ combo: String) {
  var parts = combo.lowercased().split(separator: "+").map(String.init)
  if combo.hasSuffix("++") { parts.append("=") }
  let name = parts.removeLast()
  var flags = CGEventFlags()
  for m in parts { guard let f = modFlags[m] else { fatalError("unknown modifier \(m)") }; flags.insert(f) }
  guard let code = codes[name] else { fatalError("unknown key \(name)") }
  let src = CGEventSource(stateID: .privateState)
  for down in [true, false] {
    let e = CGEvent(keyboardEventSource: src, virtualKey: code, keyDown: down)!
    e.flags = flags
    post(e, pid)
  }
}

func type(_ pid: pid_t, _ text: String, _ delay: UInt32) {
  let src = CGEventSource(stateID: .privateState)
  for ch in text {
    let s = String(ch); let lower = s.lowercased()
    let code = codes[lower] ?? 0
    for down in [true, false] {
      let e = CGEvent(keyboardEventSource: src, virtualKey: code, keyDown: down)!
      var units = Array(s.utf16)
      e.keyboardSetUnicodeString(stringLength: units.count, unicodeString: &units)
      if s != lower { e.flags = .maskShift }
      post(e, pid)
    }
    usleep(delay * 1000)
  }
}

let a = CommandLine.arguments
switch a.count > 1 ? a[1] : "" {
case "activate":
  let ok = NSRunningApplication(processIdentifier: pid_t(a[2])!)?.activate(options: [.activateAllWindows]) ?? false
  print("activated", ok)
case "move":
  let pt = CGPoint(x: Double(a[3])!, y: Double(a[4])!)
  post(CGEvent(mouseEventSource: nil, mouseType: .mouseMoved, mouseCursorPosition: pt, mouseButton: .left)!, pid_t(a[2])!)
case "resize":
  // resize <pid> <x> <y> <w> <h>: the app's first window, through Accessibility.
  let app = AXUIElementCreateApplication(pid_t(a[2])!)
  var value: CFTypeRef?
  guard AXUIElementCopyAttributeValue(app, kAXWindowsAttribute as CFString, &value) == .success,
        let wins = value as? [AXUIElement], let win = wins.first else { print("no window"); exit(1) }
  var pos = CGPoint(x: Double(a[3])!, y: Double(a[4])!)
  var size = CGSize(width: Double(a[5])!, height: Double(a[6])!)
  let r1 = AXUIElementSetAttributeValue(win, kAXPositionAttribute as CFString, AXValueCreate(.cgPoint, &pos)!)
  let r2 = AXUIElementSetAttributeValue(win, kAXSizeAttribute as CFString, AXValueCreate(.cgSize, &size)!)
  print("resize", r1.rawValue, r2.rawValue)
case "hidscroll":
  // hidscroll <pid> <x> <y> <lines> [mods]: activate the app, then a real wheel at the point.
  let pid = pid_t(a[2])!
  _ = NSRunningApplication(processIdentifier: pid)?.activate(options: [.activateAllWindows])
  usleep(400_000)
  let pt = CGPoint(x: Double(a[3])!, y: Double(a[4])!)
  var flags = CGEventFlags()
  if a.count > 6 { for m in a[6].split(separator: "+") { flags.insert(modFlags[String(m)]!) } }
  CGEvent(mouseEventSource: nil, mouseType: .mouseMoved, mouseCursorPosition: pt, mouseButton: .left)!.post(tap: .cghidEventTap)
  usleep(200_000)
  let front = NSWorkspace.shared.frontmostApplication?.processIdentifier ?? 0
  if front != pid { print("not frontmost, front is", front); exit(3) }
  let e = CGEvent(scrollWheelEvent2Source: nil, units: .line, wheelCount: 1, wheel1: Int32(a[5])!, wheel2: 0, wheel3: 0)!
  e.location = pt; e.flags = flags
  e.post(tap: .cghidEventTap)
  print("hidscroll sent")
case "perms":
  print("accessibility", AXIsProcessTrusted())
  print("screen_capture", CGPreflightScreenCaptureAccess())
  print("post_event", CGPreflightPostEventAccess())
case "windows":
  let pid = Int(a[2])!
  let list = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as! [[String: Any]]
  for w in list where (w[kCGWindowOwnerPID as String] as? Int) == pid && (w[kCGWindowLayer as String] as? Int) == 0 {
    let b = w[kCGWindowBounds as String] as! [String: CGFloat]
    print(w[kCGWindowNumber as String]!, Int(b["X"]!), Int(b["Y"]!), Int(b["Width"]!), Int(b["Height"]!),
          (w[kCGWindowName as String] as? String) ?? "")
  }
case "key":
  let pid = pid_t(a[2])!
  for c in a[3...] { if let ms = Double(c) { usleep(UInt32(ms * 1000)) } else { key(pid, c) } }
case "type":
  type(pid_t(a[2])!, a[3], a.count > 4 ? UInt32(a[4])! : 60)
case "scroll":
  let pid = pid_t(a[2])!
  let pt = CGPoint(x: Double(a[3])!, y: Double(a[4])!)
  var flags = CGEventFlags()
  if a.count > 6 { for m in a[6].split(separator: "+") { flags.insert(modFlags[String(m)]!) } }
  // The window under the point, so AppKit routes the wheel to the view there.
  let list = CGWindowListCopyWindowInfo([.optionOnScreenOnly, .excludeDesktopElements], kCGNullWindowID) as! [[String: Any]]
  var wid: Int64 = 0
  for w in list where (w[kCGWindowOwnerPID as String] as? Int) == Int(pid) && (w[kCGWindowLayer as String] as? Int) == 0 {
    let b = w[kCGWindowBounds as String] as! [String: CGFloat]
    if CGRect(x: b["X"]!, y: b["Y"]!, width: b["Width"]!, height: b["Height"]!).contains(pt) { wid = Int64(w[kCGWindowNumber as String] as! Int); break }
  }
  let mv = CGEvent(mouseEventSource: nil, mouseType: .mouseMoved, mouseCursorPosition: pt, mouseButton: .left)!
  mv.setIntegerValueField(.mouseEventWindowUnderMousePointer, value: wid)
  mv.setIntegerValueField(.mouseEventWindowUnderMousePointerThatCanHandleThisEvent, value: wid)
  post(mv, pid)
  let e = CGEvent(scrollWheelEvent2Source: nil, units: .line, wheelCount: 1, wheel1: Int32(a[5])!, wheel2: 0, wheel3: 0)!
  e.location = pt; e.flags = flags
  e.setIntegerValueField(.mouseEventWindowUnderMousePointer, value: wid)
  e.setIntegerValueField(.mouseEventWindowUnderMousePointerThatCanHandleThisEvent, value: wid)
  post(e, pid)
  print("scroll window", wid)
default:
  FileHandle.standardError.write("usage: mactool perms|windows|key|type|scroll\n".data(using: .utf8)!); exit(2)
}
