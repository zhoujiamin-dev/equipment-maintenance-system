"""Use a brand-new unexposed MySQL container to test the V1 upgrade."""
import subprocess
import time
from pathlib import Path


def verify():
    root = Path(__file__).resolve().parents[1]/"backend/equipment-server"
    cid = subprocess.check_output(["docker","run","-d","--rm","--network","none",
        "-e","MYSQL_ALLOW_EMPTY_PASSWORD=yes","-e","MYSQL_DATABASE=lab","mysql:8.0"],text=True).strip()
    if len(cid)!=64 or not __debug__:
        raise RuntimeError("Expected a new disposable MySQL container and enabled assertions")
    try:
        def sql(query):
            return subprocess.check_output(["docker","exec","-i",cid,"mysql","-h127.0.0.1",
                "-uroot","--default-character-set=utf8mb4","-NB","lab"],input=query.encode())
        for _ in range(90):
            status = subprocess.run(["docker","exec",cid,"mysqladmin","-h127.0.0.1","ping"],capture_output=True)
            if status.returncode==0:
                break
            time.sleep(1)
        sql((root/"equipment_db.sql").read_text(encoding="utf-8-sig"))
        sql("INSERT INTO work_order(equipment_id,title,status) VALUES(3,'迁移验证','待处理')")
        tables = ("sys_user","sys_role","sys_user_role","equipment","work_order","ai_analysis")
        fields = {t:sql(f"SHOW COLUMNS FROM {t}").decode().splitlines() for t in tables}
        def snapshot(t):
            names = ",".join(''+row.split()[0] for row in fields[t])
            return set(sql(f"SELECT {names} FROM {t}").splitlines())
        before = {t:snapshot(t) for t in tables}
        for step in ("001_orders","002_tools","003_approval","004_platform"):
            sql((root/"sql"/(step+".sql")).read_text(encoding="utf8"))
        for table in tables:
            now = snapshot(table)
            assert before[table] <= now if table=="sys_role" else before[table]==now, table
        assert sql("SELECT COUNT(*) FROM work_order WHERE version<>0 OR request_key IS NOT NULL").strip()==b"0"
        assert sql("SELECT COUNT(*) FROM sys_role WHERE role_code='VIEWER'").strip()==b"1"
        print("All legacy row values retained", {t:len(v) for t,v in before.items()})
        # This instance is disposable. Only seed demo users after testing the V1 migration.
        sql((root/"sql"/"demo.sql").read_text(encoding="utf8"))
        enabled = sql("""SELECT u.username,r.role_code FROM sys_user u
            JOIN sys_user_role ur ON ur.user_id=u.id JOIN sys_role r ON r.id=ur.role_id
            WHERE u.status='正常' ORDER BY u.username""").decode().splitlines()
        assert enabled == [f"{role}\t{role.upper()}" for role in ("admin","viewer","worker")]
        print("V2 demo usernames and roles OK")
    finally:
        subprocess.run(["docker","stop",cid],check=True,stdout=subprocess.DEVNULL)


if __name__=="__main__":
    verify()
