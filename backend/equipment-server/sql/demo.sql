SET NAMES utf8mb4;
-- Empty V2 demo only. New users with no access to any pre-existing instance.
INSERT INTO equipment(equipment_no,equipment_name,equipment_type,status,location)
VALUES ('EM-V2-M','主轴电机','电机','正常','装配一线'),
       ('EM-V2-P','循环水泵','水泵','正常','动力站'),
       ('EM-V2-B','输送轴承','轴承','正常','传送区');
INSERT INTO spare_part(equipment_id,name,stock)
SELECT id,'轴承',6 FROM equipment WHERE equipment_no IN ('EM-V2-M','EM-V2-P','EM-V2-B');
INSERT INTO work_order(equipment_id,title,description,status,result)
SELECT id,'定期保养','上次巡检','已完成','已核验润滑记录' FROM equipment WHERE equipment_no='EM-V2-M';
-- Passwords only work on isolated demo installations, change before any other use.
INSERT INTO sys_user(username,password,nickname) VALUES
 ('demo-worker','$2a$12$.V63OQ0Le14B.2ao9ktTr..Mycfx98NYsJwHfWd8xBl3J5W8tml6S','演示维修员'),('demo-admin','$2a$12$SJKtsNOykfVnm1JmU0T1EOAcMZl6xh0tTAnUGTVeKa7yugzQlv1CC','演示管理员');
INSERT INTO sys_user_role(user_id,role_id)
SELECT u.id,r.id FROM sys_user u JOIN sys_role r ON
 (u.username='demo-worker' AND r.role_code='WORKER') OR (u.username='demo-admin' AND r.role_code='ADMIN');

INSERT INTO sys_user(username,password,nickname) VALUES ('demo-viewer','$2a$12$0muQVZwx./SjXN6iuu13BOHJpupdkbDOqSxBifcijlMizsvYXH3Ya','演示观察员');
INSERT INTO sys_user_role(user_id,role_id)
SELECT u.id,r.id FROM sys_user u JOIN sys_role r ON r.role_code='VIEWER'
WHERE u.username='demo-viewer';
UPDATE equipment SET model='M-100' WHERE equipment_no='EM-V2-M';
