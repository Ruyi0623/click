-- Click 数据库表结构（由 SQLAlchemy 模型导出，仅供参考）
-- 实际建表请用 Alembic 迁移：cd backend && alembic upgrade head


CREATE TABLE collections (
	id VARCHAR(36) NOT NULL, 
	couple_id VARCHAR(36) NOT NULL, 
	name VARCHAR(50) NOT NULL, 
	cover_photo_id VARCHAR(36), 
	created_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(couple_id) REFERENCES couples (id), 
	FOREIGN KEY(cover_photo_id) REFERENCES photos (id)
)

;


CREATE TABLE photos (
	id VARCHAR(36) NOT NULL, 
	couple_id VARCHAR(36) NOT NULL, 
	uploader_id VARCHAR(36) NOT NULL, 
	file_key VARCHAR(500) NOT NULL, 
	thumbnail_key VARCHAR(500), 
	caption VARCHAR(200), 
	width INTEGER, 
	height INTEGER, 
	taken_at DATETIME, 
	collection_id VARCHAR(36), 
	created_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(couple_id) REFERENCES couples (id), 
	FOREIGN KEY(uploader_id) REFERENCES users (id), 
	FOREIGN KEY(collection_id) REFERENCES collections (id)
)

;


CREATE TABLE users (
	id VARCHAR(36) NOT NULL, 
	phone VARCHAR(20), 
	wx_openid VARCHAR(64), 
	username VARCHAR(50), 
	password_hash VARCHAR(128), 
	email VARCHAR(100), 
	nickname VARCHAR(50) NOT NULL, 
	avatar_url VARCHAR(500), 
	birthday VARCHAR(10), 
	gender VARCHAR(10), 
	created_at DATETIME, 
	PRIMARY KEY (id), 
	UNIQUE (username), 
	UNIQUE (email)
)

;


CREATE TABLE couples (
	id VARCHAR(36) NOT NULL, 
	user1_id VARCHAR(36) NOT NULL, 
	user2_id VARCHAR(36) NOT NULL, 
	start_date DATE NOT NULL, 
	monthly_budget NUMERIC(12, 2), 
	created_at DATETIME, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_couple UNIQUE (user1_id, user2_id), 
	FOREIGN KEY(user1_id) REFERENCES users (id), 
	FOREIGN KEY(user2_id) REFERENCES users (id)
)

;


CREATE TABLE anniversaries (
	id VARCHAR(36) NOT NULL, 
	couple_id VARCHAR(36) NOT NULL, 
	title VARCHAR(100) NOT NULL, 
	date DATE NOT NULL, 
	repeat_type ENUM('none','yearly'), 
	PRIMARY KEY (id), 
	FOREIGN KEY(couple_id) REFERENCES couples (id)
)

;


CREATE TABLE capsules (
	id VARCHAR(36) NOT NULL, 
	couple_id VARCHAR(36) NOT NULL, 
	created_by VARCHAR(36) NOT NULL, 
	content TEXT NOT NULL, 
	open_at DATETIME NOT NULL, 
	is_opened BOOL, 
	created_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(couple_id) REFERENCES couples (id), 
	FOREIGN KEY(created_by) REFERENCES users (id)
)

;


CREATE TABLE diaries (
	id VARCHAR(36) NOT NULL, 
	couple_id VARCHAR(36) NOT NULL, 
	created_by VARCHAR(36) NOT NULL, 
	title VARCHAR(100), 
	content TEXT NOT NULL, 
	created_at DATETIME, 
	updated_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(couple_id) REFERENCES couples (id), 
	FOREIGN KEY(created_by) REFERENCES users (id)
)

;


CREATE TABLE footprints (
	id VARCHAR(36) NOT NULL, 
	couple_id VARCHAR(36) NOT NULL, 
	created_by VARCHAR(36) NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	latitude NUMERIC(10, 7) NOT NULL, 
	longitude NUMERIC(10, 7) NOT NULL, 
	visited_at DATE NOT NULL, 
	note TEXT, 
	created_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(couple_id) REFERENCES couples (id), 
	FOREIGN KEY(created_by) REFERENCES users (id)
)

;


CREATE TABLE funds (
	id VARCHAR(36) NOT NULL, 
	couple_id VARCHAR(36) NOT NULL, 
	name VARCHAR(100) NOT NULL, 
	target_amount NUMERIC(12, 2) NOT NULL, 
	current_amount NUMERIC(12, 2), 
	icon VARCHAR(50), 
	created_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(couple_id) REFERENCES couples (id)
)

;


CREATE TABLE magazines (
	id VARCHAR(36) NOT NULL, 
	couple_id VARCHAR(36) NOT NULL, 
	year VARCHAR(4) NOT NULL, 
	month VARCHAR(2) NOT NULL, 
	content TEXT NOT NULL, 
	generate_count INTEGER NOT NULL DEFAULT '1', 
	status VARCHAR(20) NOT NULL DEFAULT 'success', 
	created_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(couple_id) REFERENCES couples (id)
)

;


CREATE TABLE messages (
	id VARCHAR(36) NOT NULL, 
	couple_id VARCHAR(36) NOT NULL, 
	sender_id VARCHAR(36) NOT NULL, 
	type ENUM('text','image'), 
	content TEXT NOT NULL, 
	created_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(couple_id) REFERENCES couples (id), 
	FOREIGN KEY(sender_id) REFERENCES users (id)
)

;


CREATE TABLE monthly_budgets (
	id VARCHAR(36) NOT NULL, 
	couple_id VARCHAR(36) NOT NULL, 
	month VARCHAR(7) NOT NULL, 
	amount NUMERIC(12, 2) NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_couple_month UNIQUE (couple_id, month), 
	FOREIGN KEY(couple_id) REFERENCES couples (id) ON DELETE CASCADE
)

;


CREATE TABLE moods (
	id VARCHAR(36) NOT NULL, 
	couple_id VARCHAR(36) NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	emoji VARCHAR(10) NOT NULL, 
	content TEXT, 
	mood_date DATE NOT NULL, 
	PRIMARY KEY (id), 
	CONSTRAINT uq_mood UNIQUE (user_id, mood_date), 
	FOREIGN KEY(couple_id) REFERENCES couples (id), 
	FOREIGN KEY(user_id) REFERENCES users (id)
)

;


CREATE TABLE penalties (
	id VARCHAR(36) NOT NULL, 
	couple_id VARCHAR(36) NOT NULL, 
	issuer_id VARCHAR(36) NOT NULL, 
	offender_id VARCHAR(36) NOT NULL, 
	reason VARCHAR(200) NOT NULL, 
	penalty_type VARCHAR(20) NOT NULL, 
	amount NUMERIC(12, 2), 
	action VARCHAR(200), 
	photo_url VARCHAR(500), 
	note VARCHAR(500), 
	is_done BOOL, 
	done_at DATETIME, 
	created_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(couple_id) REFERENCES couples (id), 
	FOREIGN KEY(issuer_id) REFERENCES users (id), 
	FOREIGN KEY(offender_id) REFERENCES users (id)
)

;


CREATE TABLE transactions (
	id VARCHAR(36) NOT NULL, 
	couple_id VARCHAR(36) NOT NULL, 
	paid_by VARCHAR(36) NOT NULL, 
	amount NUMERIC(12, 2) NOT NULL, 
	category VARCHAR(50) NOT NULL, 
	description VARCHAR(200), 
	split_type ENUM('equal','payer_full','other_full','custom','fund'), 
	custom_amount NUMERIC(12, 2), 
	photo_url VARCHAR(500), 
	mood VARCHAR(100), 
	happened_at DATETIME, 
	created_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(couple_id) REFERENCES couples (id), 
	FOREIGN KEY(paid_by) REFERENCES users (id)
)

;


CREATE TABLE wishes (
	id VARCHAR(36) NOT NULL, 
	couple_id VARCHAR(36) NOT NULL, 
	created_by VARCHAR(36) NOT NULL, 
	content VARCHAR(200) NOT NULL, 
	is_done BOOL, 
	done_at DATETIME, 
	created_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(couple_id) REFERENCES couples (id), 
	FOREIGN KEY(created_by) REFERENCES users (id)
)

;


CREATE TABLE diary_comments (
	id VARCHAR(36) NOT NULL, 
	diary_id VARCHAR(36) NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	content VARCHAR(500) NOT NULL, 
	created_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(diary_id) REFERENCES diaries (id) ON DELETE CASCADE, 
	FOREIGN KEY(user_id) REFERENCES users (id)
)

;


CREATE TABLE diary_likes (
	id VARCHAR(36) NOT NULL, 
	diary_id VARCHAR(36) NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	created_at DATETIME, 
	PRIMARY KEY (id), 
	UNIQUE (diary_id, user_id), 
	FOREIGN KEY(diary_id) REFERENCES diaries (id) ON DELETE CASCADE, 
	FOREIGN KEY(user_id) REFERENCES users (id)
)

;


CREATE TABLE diary_photos (
	id VARCHAR(36) NOT NULL, 
	diary_id VARCHAR(36) NOT NULL, 
	file_key VARCHAR(500) NOT NULL, 
	thumbnail_key VARCHAR(500), 
	created_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(diary_id) REFERENCES diaries (id) ON DELETE CASCADE
)

;


CREATE TABLE fund_contributions (
	id VARCHAR(36) NOT NULL, 
	fund_id VARCHAR(36) NOT NULL, 
	user_id VARCHAR(36) NOT NULL, 
	amount NUMERIC(12, 2) NOT NULL, 
	type VARCHAR(10), 
	note VARCHAR(200), 
	created_at DATETIME, 
	PRIMARY KEY (id), 
	FOREIGN KEY(fund_id) REFERENCES funds (id), 
	FOREIGN KEY(user_id) REFERENCES users (id)
)

;
