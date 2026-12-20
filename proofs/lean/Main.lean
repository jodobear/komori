import Model

open Grant

def phaseName : Phase → String
  | .waiting => "waiting"
  | .approved => "approved"
  | .active => "active"
  | .timedOut => "timed_out"
  | .expired => "expired"
  | .denied => "denied"
  | .suspended => "suspended"
  | .closed => "closed"
  | .stopped => "stopped"

def effectName : Effect → String
  | .ok => "ok"
  | .revoked => "revoked"
  | .stopped => "stopped"
  | .invalidBinding => "invalid_binding"
  | .invalidInput => "invalid_input"
  | .timeout => "timeout"
  | .delivered _ => "delivered"

def parseRequest (op : String) : Option Request :=
  match op with
  | "r" => some .reconnect
  | "h" => some .hold
  | "d" => some .release
  | "f" | "g" => some .fresh
  | "l" => some .late
  | "n" => some .deny
  | "s" => some .suspend
  | "c" => some .close
  | "t" => some .burst
  | "p" => some .prompt
  | _ => if op.startsWith "a" || op.startsWith "y" then
           (op.drop 1).toNat?.map Request.approve
         else none

def parseAction (word : String) : Option Action :=
  if word == "stop" then some .stop
  else if word.startsWith "t" then (word.drop 1).toNat?.map Action.advance
  else if word.startsWith "A" then (parseRequest (word.drop 1)).map (.localOp .a)
  else if word.startsWith "B" then (parseRequest (word.drop 1)).map (.localOp .b)
  else none

def main : IO Unit := do
  let stdin ← IO.getStdin
  let mut seen := false
  repeat
    let line ← stdin.getLine
    if line.isEmpty then
      if !seen then throw (IO.userError "no histories")
      break
    seen := true
    if !line.endsWith "\n" || line.utf8ByteSize > 65536 then
      throw (IO.userError "invalid history framing")
    let mut host : Host := {}
    let mut out := #[]
    for word in line.trim.splitOn " " do
      if out.size == 512 then throw (IO.userError "too many steps")
      let some action := parseAction word | throw (IO.userError s!"invalid action {word}")
      let (next, effect) := step 1 host action
      host := next
      out := out.push s!"{phaseName host.a.phase},{phaseName host.b.phase},{effectName effect}"
    IO.println (String.intercalate " " out.toList)
