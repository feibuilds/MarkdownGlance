import Carbon
let a = CommandLine.arguments
func current() -> String { let s = TISCopyCurrentKeyboardInputSource().takeRetainedValue(); return Unmanaged<CFString>.fromOpaque(TISGetInputSourceProperty(s, kTISPropertyInputSourceID)).takeUnretainedValue() as String }
if a.count > 2 && a[1] == "set" {
  let list = TISCreateInputSourceList([kTISPropertyInputSourceID as String: a[2]] as CFDictionary, true).takeRetainedValue() as! [TISInputSource]
  if let s = list.first { print("select", TISSelectInputSource(s)) } else { print("not found", a[2]); exit(1) }
}
print(current())
