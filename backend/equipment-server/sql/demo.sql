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
-- Only the fresh V2 demo imports these two V1 fixtures. Keep their IDs reserved.
START TRANSACTION;
UPDATE sys_user SET username=CONCAT('v1-',username), status='停用'
WHERE (id=1 AND username='admin') OR (id=2 AND username='worker');

INSERT INTO sys_user(username,password,nickname) VALUES
 ('worker','$2a$12$2Q48kHXli7GJFjo55YAh5./OTMB8n8v8TaBwqB3E8OOxaFbJuOWr.','演示维修员'),
 ('admin','$2a$12$y9LFT861hvIbeDWz/yDLP.AOweTKrVwLk8bHPPAbhmlBlqCRUB3ja','演示管理员'),
 ('viewer','$2a$12$/tJnwj7dLpnaDELmkSuan.XuHhoRoCQGdXtJGyIxFzh61rHBgz0/.','演示观察员');
INSERT INTO sys_user_role(user_id,role_id)
SELECT u.id,r.id FROM sys_user u JOIN sys_role r ON r.role_code=UPPER(u.username)
WHERE u.username IN ('worker','admin','viewer');
COMMIT;

UPDATE equipment SET model='M-100' WHERE equipment_no='EM-V2-M';
