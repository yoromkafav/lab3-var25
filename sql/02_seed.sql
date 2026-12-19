INSERT OR IGNORE INTO categories(id,name,description) VALUES(1,'Торты','Торты на заказ'),(2,'Пирожные','Порционные десерты');
INSERT OR IGNORE INTO products(id,category_id,name,description,price,weight_grams) VALUES(1,1,'Торт «Медовик»','Мёд, сметанный крем',21,1000),(2,2,'Эклер ванильный','Заварное тесто',1.8,90);
-- Пользователь admin@konditerskaya.local, пароль Admin12345! создаётся приложением при первом запуске.
