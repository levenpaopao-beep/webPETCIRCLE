import re,threading
from server import topics,app
gate=threading.BoundedSemaphore(2)
def serve(self,path):
        if  ".." in path or "//" in path or "\\" in path:
            return self.reply({}, 404)
        path = path.rstrip("/") or "/"
        if path=="/index.html":path="/"
        with app.connect() as c:
            c.execute("begin")
            if path.startswith("/product/") and not app.catalog_policy.can_view(
                c.execute("select * from products where code=?", (path[9:],)).fetchone(), self.user(c)
            ):
                return self.reply({}, 404)
            is_topic = path.startswith("/collection/") and len(path.split("/")) >= 3 and path.split("/")[2] in topics.defs
            if is_topic:
                parts = path.split("/")
                if not (
                    len(parts) == 3
                    or len(parts) == 5
                    and parts[3] == "page"
                    and re.fullmatch("[1-9][0-9]{0,2}", parts[4])
                ):
                    return self.reply({}, 404)
                cfg, _ = topics.config(c, parts[2])
                if not cfg.get("enabled"):
                    return self.reply({}, 404)
            version = topics.version(c)
            row = c.execute(
                "select body from topic_html where path=? and version=?", (path, version)
            ).fetchone()
            if row:
                return self.send_bytes(
                    row[0], "application/xml" if path == "/sitemap.xml" else "text/html; charset=utf-8"
                )
            if is_topic:
                parts = path.split("/")
                data = topics.page(c, parts[2], int(parts[4]) if len(parts) == 5 else 1)
                if not data:
                    return self.reply({}, 404)
                from refresh import render

                if not gate.acquire(timeout=4):
                    return self.reply({},503)
                try:
                    body = render([data])[0].encode()
                finally:
                    gate.release()
                c.commit()
                c.execute("begin immediate")
                if topics.version(c) != version:
                    return self.reply({}, 503)
                c.execute("insert or replace into topic_html values(?,?,?)", (path, body, version))
                return self.send_bytes(body, "text/html; charset=utf-8")
            if path == "/sitemap.xml":
                from refresh import sitemap

                return self.send_bytes(sitemap(c), "application/xml")
            stale = c.execute("select body from topic_html where path=?", (path,)).fetchone()
            if stale:
                return self.send_bytes(stale[0], "text/html; charset=utf-8")
            return self.send_bytes((app.ROOT/"web/shell.html").read_bytes(),"text/html; charset=utf-8")
