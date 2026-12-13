CREATE TABLE vouchers (code text PRIMARY KEY, redeemed_at timestamptz);
INSERT INTO vouchers (code) VALUES ('smoke-000001'), ('smoke-000002');

CREATE TABLE popup_event (
    id integer PRIMARY KEY,
    title text NOT NULL,
    opening_hours text NOT NULL
);
INSERT INTO popup_event (id, title, opening_hours)
VALUES (1, '캐릭터 팝업 사은품 교환 안내', '11:00–19:00');
