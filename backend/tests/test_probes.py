"""Each probe finds what it is for, says true things about it, and leaves the rest alone."""

from __future__ import annotations

import pytest

import codeviva.probes  # noqa: F401  (registers the probes)
from codeviva.probes.base import PROBES

from .helpers import findings

# kind, file name, code, words that the question or the answer guide has to contain
FOUND = [
    ("swallowed_error", "a.py", """
def load(path):
    try:
        data = parse(path)
    except Exception:
        pass
    return data
""", ["Line 4 in `load`", "does nothing with it", "`parse` on line 3", "line 6, `return data`"]),
    ("swallowed_error", "a.py", """
def load(path):
    try:
        return open_it(path)
    except FileNotFoundError:
        return None
""", ["catches `FileNotFoundError` and returns `None`", "is it all right to carry on"]),
    ("swallowed_error", "a.js", """
async function save(user) {
  try { await db.insert(user); } catch (err) { console.log(err); }
}
""", ["only prints it", "`db.insert`", "`save` ends there"]),
    ("swallowed_error", "A.java", """
class A { int read(String s) { try { return parse(s); } catch (Exception e) { e.printStackTrace(); } return -1; } }
""", ["only prints it", "`return -1;`"]),
    ("swallowed_error", "A.cs", """
class A { void Save() { foreach (var x in items) { try { db.Send(x); } catch (Exception ex) { Console.WriteLine(ex); } } } }
""", ["only prints it", "next round"]),
    ("swallowed_error", "a.cpp", "void f() { try { risky(); } catch (...) { } }", ["does nothing with it"]),
    ("swallowed_error", "a.php", "<?php function f($p) { try { $p->send(); } catch (Exception $e) { echo $e; } }", ["only prints it"]),
    ("broad_catch", "a.py", """
def load(path):
    try:
        return parse(path)
    except Exception as error:
        raise HTTPError(500) from error
""", ["`except Exception as error`", "NameError"]),
    ("recursion", "a.py", """
def total(node):
    if node is None:
        return 0
    return node.value + total(node.next)
""", ["Line 4 in `total` calls `total` again", "`node is None` on line 2"]),
    ("recursion", "T.java", """
class T { int depth(Node n) { if (n == null) return 0; return 1 + depth(n.left); } }
""", ["calls `depth` again", "`n == null`"]),
    ("nested_loops", "a.py", """
def pairs(users, orders):
    for user in users:
        for order in orders:
            check(user, order)
""", ["`for user in users` and then `for order in orders`", "hundred times"]),
    ("nested_loops", "a.cpp", """
void f(int n) { for (int i = 0; i < n; i++) { for (int j = 0; j < n; j++) { g(i, j); } } }
""", ["`for (int i = 0; i < n; i++)`"]),
    ("reach_line", "a.py", """
def book(user, slot):
    if user is None:
        return "log in"
    for day in slot.days:
        if day.free:
            if user.credit > day.price:
                raise Booked(day)
        elif day.closed:
            log(day)
""", ["Line 7", "`user is None` is false, or it would have stopped", "`day.free` is true", "`user.credit > day.price` is true"]),
    ("reach_line", "a.js", """
function f(a, b) {
  if (!a) return 1;
  if (b > 2) { go(); } else if (b === 1) { while (a.next) { throw new Error("x"); } }
}
""", ["`!a` is false", "`b > 2` is false", "`b === 1` is true", "`a.next` is true"]),
    ("boundary", "a.py", """
def withdraw(self, amount):
    if amount <= self.balance:
        self.balance -= amount
""", ["`amount <= self.balance`", "`<` instead", "`<=` the test is true for that case", "`<` it would be false"]),
    ("change_impact", {"a.py": "from money import total\ndef cart():\n    return total(1)\n",
                       "b.py": "from money import total\ndef bill():\n    return total(2)\n",
                       "money.py": "def total(x):\n    return x\n"}, None,
     ["`total` needs one more argument", "Used in 2 places", "`cart` (a.py:3)", "`bill` (b.py:3)"]),
    ("never_called", "a.py", """
def used():
    return 1

def old_total(items):
    result = 0
    for item in items:
        result += item
    return result

print(used())
""", ["`old_total`", "Nowhere"]),
    ("generator", "a.py", "def rows(f):\n    for line in f:\n        yield line\n", ["Line 3 in `rows` uses `yield`"]),
    ("own_decorator", "a.py", """
def retry(times):
    def around(fn):
        def again(*args):
            return fn(*args)
        return again
    return around

@retry(3)
def send(mail):
    post(mail)
""", ["`send` has `@retry` above it", "Not `send`, but `again` inside `retry` (a.py:3)"]),
    ("override", "a.cpp", """
class Shape { public: virtual double area() { return 0; } };
class Circle : public Shape { public: double area() override { return 3; } };
""", ["`Shape` and `Circle` both have", "The one in `Circle`", "virtual in `Shape`"]),
    ("override", "a.cpp", """
class Shape { public: double area() { return 0; } };
class Circle : public Shape { public: double area() { return 3; } };
""", ["The one in `Shape`", "not virtual"]),
    ("override", "a.py", """
class Animal:
    def speak(self):
        return "..."
class Dog(Animal):
    def speak(self):
        return "Woof"
""", ["The one in `Dog` (a.py:5)"]),
    ("token_made", "a.js", """
const jwt = require("jsonwebtoken");
function login(user) { return jwt.sign({ id: user.id }, KEY, { expiresIn: "1h" }); }
""", ["Line 2 in `login` makes the token", "`{ id: user.id }`", "It has an expiry date"]),
    ("token_made", "a.py", "import jwt\ndef login(user):\n    return jwt.encode({'id': user.id}, KEY)\n", ["No expiry date"]),
    ("token_checked", "a.js", """
const jwt = require("jsonwebtoken");
function auth(req, res, next) {
  try { req.user = jwt.verify(req.token, KEY); next(); } catch (e) { res.status(401).end(); }
}
""", ["`jwt.verify` refuses the token", "caught on line 3"]),
    ("token_checked", "a.js", 'const jwt = require("jsonwebtoken");\nfunction auth(t) { return jwt.decode(t); }\n', ["not `verify`"]),
    ("password_hashed", "a.js", "async function register(b) { const hash = await bcrypt.hash(b.password, 10); }", ["Why not encrypt", "What does the 10 do?"]),
    ("password_hashed", "a.py", "def save(password):\n    return hashlib.md5(password.encode()).hexdigest()\n", ["MD5", "billions"]),
    ("password_checked", "a.py", "def login(u, password):\n    return check_password_hash(u.hash, password)\n", ["how does line 2 in `login` know"]),
    ("password_checked", "a.py", "def login(user, password):\n    if user.password == password:\n        return True\n", ["plain text", "`user.password == password`"]),
    ("guarded", "a.py", '@app.route("/admin")\n@login_required\ndef admin():\n    return page()\n', ["`@login_required`", "`GET /admin`"]),
    ("guarded", "a.js", 'function remove(req, res) {}\nrouter.delete("/posts/:id", requireAuth, remove);\n', ["`requireAuth`", "`DELETE /posts/:id`"]),
    ("guarded", "A.cs", '[Route("api/[controller]")] class PostsController { [HttpDelete("{id}")] [Authorize] public void Delete(int id) { db.Remove(id); } }', ["`[Authorize]`", "`DELETE /api/posts/{id}`"]),
    ("unchecked_answer", "a.js", 'async function load() { const r = await fetch("/api/users"); return r.json(); }', ["`\"/api/users\"`", "`res.ok`"]),
    ("unchecked_answer", "a.py", "import requests\ndef load(u):\n    return requests.get(u).json()\n", ["waits for ever", "raise_for_status"]),
    ("to_the_server", {
        "web/auth.js": "const API_URL = \"/api/users/\";\nexport const login = async (data) => { const r = await axios.post(API_URL + \"login\", data); return r.data; };\n",
        "server/app.js": "app.use(\"/api/users\", require(\"./userRoutes\"));\n",
        "server/userRoutes.js": "const { loginUser } = require(\"./users\");\nrouter.post(\"/login\", loginUser);\n",
        "server/users.js": "const loginUser = async (req, res) => { const u = await User.findOne(req.body); res.json(u); };\nmodule.exports = { loginUser };\n",
    }, None, ["sends a `POST /api/users/login` request", "`loginUser` (server/users.js:1)", "`User.findOne`"]),
    ("localhost", "a.jsx", 'export const load = () => axios.get("http://localhost:5000/api");', ["`http://localhost:5000`"]),
    ("cors", "a.py", "app = Flask(__name__)\nCORS(app)\n", ["Line 2 of `a.py` switches on CORS"]),
    ("cors", "a.js", 'const app = express();\napp.use(cors());\n', ["Line 2 of `a.js`"]),
    ("secret_in_code", "a.py", 'app.config["SECRET_KEY"] = "hunter2hunter2"\n', ["`SECRET_KEY`", "history"]),
    ("secret_in_code", "a.js", 'const key = process.env.JWT_SECRET || "fallback1";\n', ["forgets to set `JWT_SECRET`"]),
    ("debug_mode", "a.py", 'app.run(debug=True)\n', ["`debug=True`"]),
    ("sql_from_text", "a.py", 'def find(name):\n    cur.execute(f"SELECT * FROM users WHERE name = \'{name}\'")\n', ["puts `name` straight into the SQL"]),
    ("sql_from_text", "a.py", 'def find(name):\n    cur.execute("SELECT * FROM users WHERE name = \'%s\'" % name)\n', ["puts `name` straight"]),
    ("sql_from_text", "A.java", 'class A { void f(String id) { st.executeQuery("SELECT * FROM users WHERE id = " + id); } }', ["puts `id` straight"]),
    ("sql_from_text", "a.php", '<?php function f($c, $id) { return mysqli_query($c, "SELECT * FROM users WHERE id = $id"); }', ["puts `$id` straight"]),
    ("sql_from_text", "a.php", "<?php $sql = 'SELECT * FROM c WHERE x = 1'; $sql .= \" AND kind = '\" . $_GET['kind'] . \"'\"; $db->query($sql);", ["puts `$_GET['kind']` straight", "' OR '1'='1"]),
    ("sql_from_text", "a.py", "def f(db, name):\n    query = 'SELECT * FROM t WHERE a = 1'\n    query += f\" AND name = '{name}'\"\n    db.execute(query)\n", ["puts `name` straight"]),
    ("sql_from_text", "A.cs", 'class A { void F(string id) { var q = $"DELETE FROM users WHERE id = {id}"; } }', ["puts `id` straight"]),
    ("placeholder", "a.php", '<?php function f($db) { $q = $db->prepare("SELECT * FROM users WHERE id = :id"); }', ["`:id` in the query"]),
    ("sql_clause", "a.py", 'def take():\n    db.execute("SELECT id FROM jobs FOR UPDATE SKIP LOCKED")\n', ["`SKIP LOCKED`", "line 2 in `take`"]),
    ("sql_clause", "a.py", 'def list_all():\n    db.execute("""SELECT u.name FROM users u\n    LEFT JOIN orders o ON o.user_id = u.id""")\n', ["`LEFT JOIN`", "line 3"]),
    ("query_in_loop", "a.py", 'def f(ids):\n    for i in ids:\n        cur.execute("SELECT * FROM a WHERE id = ?", (i,))\n', ["Line 3 in `f` makes a query", "line 2"]),
    ("await_in_loop", "a.js", "async function f(ids) { for (const id of ids) { await loadUser(id); } }", ["`Promise.all`", "five seconds"]),
    ("check_then_save", "a.js", """
async function register(req, res) {
  const old = await User.findOne({ email: req.body.email });
  if (old) { return res.status(400).json({}); }
  const user = await User.create(req.body);
}
""", ["`User.findOne` on line 2", "line 4 saves it"]),
    ("check_then_save", "a.py", """
def book(patient, slot):
    taken = fetch_one("SELECT id FROM bookings WHERE slot_id = ?", (slot,))
    if taken:
        return {"error": "taken"}
    db.execute("INSERT INTO bookings (patient, slot) VALUES (?, ?)", (patient, slot))
""", ["`fetch_one` on line 2", "line 5 saves it"]),
    ("check_then_save", "A.java", """
class A { Object f(User u) { if (repo.existsByName(u.name)) { return error(); } repo.save(u); return ok(); } }
""", ["`repo.existsByName` on line 1"]),
    ("all_or_nothing", "a.py", """
def move(a, b, n):
    db.execute("UPDATE accounts SET x = x - ? WHERE id = ?", (n, a))
    db.execute("UPDATE accounts SET x = x + ? WHERE id = ?", (n, b))
    db.commit()
""", ["after line 2 and before line 3", "`db.commit()` on line 4"]),
    ("effect", "A.jsx", """
function A({ id }) {
  const [user, setUser] = useState(null);
  const [open, setOpen] = useState(false);
  useEffect(() => { load(id).then(setUser); }, [id]);
  return <b>{user}</b>;
}
""", ["depends on `id`", "Not when only `user` changes"]),
    ("effect", "A.jsx", """
function A() {
  const [n, setN] = useState(0);
  useEffect(() => { setN(read()); }, []);
  return <b>{n}</b>;
}
""", ["ends with `[]`", "changes `n`", "never stop"]),
    ("effect", "A.jsx", """
function A() {
  useEffect(() => { setInterval(tick, 1000); }, []);
  return <b/>;
}
""", ["nothing stops it", "`clearInterval`"]),
    ("update_from_old", "A.jsx", """
function A() {
  const [n, setN] = useState(0);
  return <button onClick={() => setN(old => old + 1)}>{n}</button>;
}
""", ["hands a function to `setN`"]),
    ("index_as_key", "A.jsx", "function A({ items }) { return <ul>{items.map((item, index) => <li key={index}>{item}</li>)}</ul>; }", ["`items`"]),
    ("tuning", "a.py", "def train(x, y):\n    model.fit(x, y, epochs=50, batch_size=32)\n", ["`epochs` to `50`", "by heart"]),
    ("number", "a.py", "LEASE_SECONDS = 15\n\ndef renew():\n    wait(LEASE_SECONDS)\n", ["`LEASE_SECONDS` is 15", "`renew` (a.py:3)", "with 1, and with 150"]),
    ("number", "a.py", "def match(score):\n    if score > 0.75:\n        return True\n", ["`score > 0.75`", "with 0.1, and with 0.99"]),
    ("money_as_float", "A.java", "class Account { private double balance; }", ["`balance` as a `double`", "BigDecimal"]),
    ("structure", "a.py", "def f(rows):\n    seen = set()\n    for r in rows:\n        if r in seen:\n            continue\n        seen.add(r)\n", ["`seen` on line 2", "a set"]),
    ("structure", "a.cpp", "void f() { std::queue<int> jobs; jobs.push(1); }", ["`jobs`", "a queue"]),
    ("pattern", "a.py", 'EMAIL = re.compile(r"^[^@]+@[^@]+\\.\\w{2,4}$")\n', ["`[^@]+`", "any character except `@`, once or more"]),
    ("split", "a.py", "a, b, c, d = train_test_split(x, y, test_size=0.2, random_state=42)\n", ["20% of the data", "random_state=42"]),
    ("leak", "a.py", "scaler = StandardScaler()\nx = scaler.fit_transform(x)\na, b, c, d = train_test_split(x, y)\n", ["on line 2", "on line 3"]),
    ("typed_text", "a.py", 'age = int(input("Age: "))\n', ["ValueError", "Nothing here catches it"]),
    ("typed_text", "a.cpp", "int main() { int age; cin >> age; }", ["`cin.clear()`"]),
    ("typed_text", "A.java", "class A { void f(Scanner in) { int n = in.nextInt(); } }", ["InputMismatchException"]),
    ("typed_text", "A.cs", "class A { void F() { int n = int.Parse(Console.ReadLine()); } }", ["FormatException"]),
    ("open_file", "a.py", 'def save(x):\n    f = open("a.txt", "w")\n    f.write(x)\n    f.close()\n', ["`f.close()` on line 4"]),
    ("open_file", "a.cpp", 'void f() { ifstream in("a.txt"); string s; in >> s; }', ["The file is not there"]),
    ("never_freed", "a.cpp", "void f() { Node* n = new Node(); use(n); }", ["`new Node()`", "no `delete`"]),
    ("lock", "a.py", "def add(self):\n    with self._lock:\n        self.count += 1\n", ["the lock `self._lock`", "`self.count += 1`"]),
    ("lock", "A.cs", "class A { void Add() { lock (_gate) { n++; } } }", ["the lock `_gate`"]),
    ("shared_default", "a.py", "def add(x, items=[]):\n    items.append(x)\n    return items\n", ["`items=[]`", "so it does remember"]),
    ("script", "read.php", """<?php
header('Content-Type: application/json');
$database = new Database();
$db = $database->connect();
$post = new Post($db);
$result = $post->read();
$num = $result->rowCount();
echo json_encode($num);
""", ["`read.php` from top to bottom", "`$database->connect`"]),
    ("private_field", "A.java", """
class Account {
  private int balance;
  void withdraw(int n) { if (n <= balance) { balance -= n; } }
}
""", ["`balance` in `Account` is private", "`withdraw` (A.java:3)"]),
    ("private_field", "a.cpp", """
class Account { int balance; public: void withdraw(int n) { if (n <= balance) balance -= n; } };
""", ["`balance` in `Account`"]),
    ("find_it", "a.js", 'mongoose.connect(process.env.MONGO_URL);\n', ["connects to its database", "`a.js`, line 1"]),
    ("test_proves", {"tests/test_a.py": "from money import total\ndef test_total_adds_tax():\n    x = 1\n    assert total(x) == 2\n",
                     "money.py": "def total(x):\n    return x + 1\n"}, None, ["`test_total_adds_tax`", "It uses `total`"]),
]  # fmt: skip

LEFT_ALONE = [
    ("swallowed_error", "a.py", "def f():\n    try:\n        g()\n    except ValueError as e:\n        raise Bad() from e\n"),
    ("swallowed_error", "a.js", "function f() { try { g(); } catch (e) { setError(e.message); } }"),
    ("recursion", "a.py", "class A:\n    def save(self):\n        self.db.save()\n        super().save()\n"),
    ("recursion", "a.py", "def get(url):\n    return requests.get(url)\n"),
    ("never_called", "a.py", "@app.get('/x')\ndef show_it():\n    a = 1\n    b = 2\n    return a + b\n"),
    ("own_decorator", "a.py", "def keep(fn):\n    ALL.append(fn)\n    return fn\n\n@keep\ndef f():\n    pass\n"),
    ("token_checked", "a.py", "def read(b):\n    return b.decode()\n"),
    ("password_checked", "a.js", 'function f(a) { if (a.password !== a.confirmPassword) return "no"; }'),
    ("unchecked_answer", "a.js", 'async function f() { const r = await fetch("/a"); if (!r.ok) throw 1; return r.json(); }'),
    ("localhost", "server.js", 'const express = require("express"); console.log("http://localhost:5000");'),
    ("cors", "a.js", 'app.use(cors({ origin: "https://a.b" }));'),
    ("sql_from_text", "a.py", 'def f(ids):\n    q = f"SELECT * FROM a WHERE id IN ({placeholders})"\n'),
    ("sql_from_text", "a.py", 'def f(n):\n    db.execute("SELECT * FROM a WHERE id = %s", (n,))\n'),
    ("placeholder", "a.py", 'CASES = [Case("no lock", "SELECT id FROM jobs WHERE id = $1")]\n'),
    ("placeholder", "a.py", 'def f(n):\n    return "Is this from a user? SELECT one"\n'),
    ("sql_from_text", "a.js", "const text = `Select a seat from the ${name} list`;"),
    ("query_in_loop", "a.py", "def f(rows):\n    for row in db.execute('SELECT 1 FROM a'):\n        print(row)\n"),
    ("await_in_loop", "a.py", "async def f():\n    while True:\n        await work()\n"),
    ("check_then_save", "a.js", "async function f(q) { const u = await User.findOne(q); if (!u) return null; u.n = 1; await u.save(); }"),
    ("never_called", "page.jsx", "export default function Page() {\n  const a = 1;\n  const b = 2;\n  return <b>{a + b}</b>;\n}\n"),
    ("effect", "A.jsx", "function A() { useEffect(() => { const t = setInterval(x, 9); return () => clearInterval(t); }, []); return <b/>; }", "effect_left_running"),
    ("number", "a.js", "for (let i = 0; i < 25; i++) { go(i); }"),
    ("number", "a.py", "def f(r):\n    if r.status_code >= 400:\n        return 1\n"),
    ("script", "a.py", "import a\nLIMIT = 1\n\ndef f():\n    a.b()\n    a.c()\n    a.d()\n\nif __name__ == '__main__':\n    f()\n"),
    ("structure", "a.py", "def f(rows):\n    seen = set()\n    seen.add(1)\n    return seen\n"),
    ("leak", "a.py", "a, b, c, d = train_test_split(x, y)\nscaler = StandardScaler()\na = scaler.fit_transform(a)\n"),
    ("open_file", "a.py", 'def f():\n    with open("a") as f:\n        return f.read()\n'),
    ("never_freed", "a.cpp", "void f() { Node* n = new Node(); delete n; }"),
    ("shared_default", "a.py", "def f(x, items=None):\n    return items\n"),
]  # fmt: skip


@pytest.mark.parametrize(
    "kind, name, code, words", FOUND, ids=[f"{row[0]}-{i}" for i, row in enumerate(FOUND)]
)
def test_finds(kind: str, name: str | dict[str, str], code: str | None, words: list[str]) -> None:
    found = findings(kind, name if isinstance(name, dict) else {name: code or ""})
    assert found, f"{kind} found nothing"
    drafts = ["\n".join([f.draft.question, *f.draft.good_answer, f.draft.follow_up]) for f in found]
    assert any(all(word in draft for word in words) for draft in drafts), "\n\n".join(drafts)


@pytest.mark.parametrize("row", LEFT_ALONE, ids=[f"{row[0]}-{i}" for i, row in enumerate(LEFT_ALONE)])
def test_leaves_alone(row: tuple[str, ...]) -> None:
    kind, name, code, *only = row
    found = findings(kind, {name: code})
    if only:
        found = [f for f in found if f.kind == only[0]]
    assert not found, found[0].draft.question


def test_every_probe_has_an_example() -> None:
    # These need a whole program, and are tested with the sample project.
    assert set(PROBES) - {row[0] for row in FOUND} == {"call_chain", "centrepiece"}
