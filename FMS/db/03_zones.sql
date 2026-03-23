-- map_zones 및 carts home_zone_id 초기 데이터

-- 반출 구역 (DROPOFF) 1개
INSERT INTO map_zones (zone_type, name, waypoint_x, waypoint_z, ros_x, ros_y) VALUES
  ('DROPOFF', 'Export_Zone', -151.4, -153.95, -54.8, 29.05);

-- 충전 구역 (CHARGE) 50개
INSERT INTO map_zones (zone_type, name, waypoint_x, waypoint_z, ros_x, ros_y) VALUES
  ('CHARGE', 'ChargingZone_001', -143.0106, -53.75, -46.4106, 129.25),
  ('CHARGE', 'ChargingZone_002', -139.0106, -53.75, -42.4106, 129.25),
  ('CHARGE', 'ChargingZone_003', -135.0106, -53.75, -38.4106, 129.25),
  ('CHARGE', 'ChargingZone_004', -131.0106, -53.75, -34.4106, 129.25),
  ('CHARGE', 'ChargingZone_005', -127.0106, -53.75, -30.4106, 129.25),
  ('CHARGE', 'ChargingZone_006', -123.0106, -53.75, -26.4106, 129.25),
  ('CHARGE', 'ChargingZone_007', -119.0106, -53.75, -22.4106, 129.25),
  ('CHARGE', 'ChargingZone_008', -115.0106, -53.75, -18.4106, 129.25),
  ('CHARGE', 'ChargingZone_009', -111.0106, -53.75, -14.4106, 129.25),
  ('CHARGE', 'ChargingZone_010', -107.0106, -53.75, -10.4106, 129.25),
  ('CHARGE', 'ChargingZone_011', -143.0106, -48.25, -46.4106, 134.75),
  ('CHARGE', 'ChargingZone_012', -139.0106, -48.25, -42.4106, 134.75),
  ('CHARGE', 'ChargingZone_013', -135.0106, -48.25, -38.4106, 134.75),
  ('CHARGE', 'ChargingZone_014', -131.0106, -48.25, -34.4106, 134.75),
  ('CHARGE', 'ChargingZone_015', -127.0106, -48.25, -30.4106, 134.75),
  ('CHARGE', 'ChargingZone_016', -123.0106, -48.25, -26.4106, 134.75),
  ('CHARGE', 'ChargingZone_017', -119.0106, -48.25, -22.4106, 134.75),
  ('CHARGE', 'ChargingZone_018', -115.0106, -48.25, -18.4106, 134.75),
  ('CHARGE', 'ChargingZone_019', -111.0106, -48.25, -14.4106, 134.75),
  ('CHARGE', 'ChargingZone_020', -107.0106, -48.25, -10.4106, 134.75),
  ('CHARGE', 'ChargingZone_021', -143.0106, -42.75, -46.4106, 140.25),
  ('CHARGE', 'ChargingZone_022', -139.0106, -42.75, -42.4106, 140.25),
  ('CHARGE', 'ChargingZone_023', -135.0106, -42.75, -38.4106, 140.25),
  ('CHARGE', 'ChargingZone_024', -131.0106, -42.75, -34.4106, 140.25),
  ('CHARGE', 'ChargingZone_025', -127.0106, -42.75, -30.4106, 140.25),
  ('CHARGE', 'ChargingZone_026', -123.0106, -42.75, -26.4106, 140.25),
  ('CHARGE', 'ChargingZone_027', -119.0106, -42.75, -22.4106, 140.25),
  ('CHARGE', 'ChargingZone_028', -115.0106, -42.75, -18.4106, 140.25),
  ('CHARGE', 'ChargingZone_029', -111.0106, -42.75, -14.4106, 140.25),
  ('CHARGE', 'ChargingZone_030', -107.0106, -42.75, -10.4106, 140.25),
  ('CHARGE', 'ChargingZone_031', -143.0106, -37.25, -46.4106, 145.75),
  ('CHARGE', 'ChargingZone_032', -139.0106, -37.25, -42.4106, 145.75),
  ('CHARGE', 'ChargingZone_033', -135.0106, -37.25, -38.4106, 145.75),
  ('CHARGE', 'ChargingZone_034', -131.0106, -37.25, -34.4106, 145.75),
  ('CHARGE', 'ChargingZone_035', -127.0106, -37.25, -30.4106, 145.75),
  ('CHARGE', 'ChargingZone_036', -123.0106, -37.25, -26.4106, 145.75),
  ('CHARGE', 'ChargingZone_037', -119.0106, -37.25, -22.4106, 145.75),
  ('CHARGE', 'ChargingZone_038', -115.0106, -37.25, -18.4106, 145.75),
  ('CHARGE', 'ChargingZone_039', -111.0106, -37.25, -14.4106, 145.75),
  ('CHARGE', 'ChargingZone_040', -107.0106, -37.25, -10.4106, 145.75),
  ('CHARGE', 'ChargingZone_041', -143.0106, -31.75, -46.4106, 151.25),
  ('CHARGE', 'ChargingZone_042', -139.0106, -31.75, -42.4106, 151.25),
  ('CHARGE', 'ChargingZone_043', -135.0106, -31.75, -38.4106, 151.25),
  ('CHARGE', 'ChargingZone_044', -131.0106, -31.75, -34.4106, 151.25),
  ('CHARGE', 'ChargingZone_045', -127.0106, -31.75, -30.4106, 151.25),
  ('CHARGE', 'ChargingZone_046', -123.0106, -31.75, -26.4106, 151.25),
  ('CHARGE', 'ChargingZone_047', -119.0106, -31.75, -22.4106, 151.25),
  ('CHARGE', 'ChargingZone_048', -115.0106, -31.75, -18.4106, 151.25),
  ('CHARGE', 'ChargingZone_049', -111.0106, -31.75, -14.4106, 151.25),
  ('CHARGE', 'ChargingZone_050', -107.0106, -31.75, -10.4106, 151.25);

-- carts home_zone_id 연결 (cart_id N → ChargingZone_00N)
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_001') WHERE cart_id = 1;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_002') WHERE cart_id = 2;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_003') WHERE cart_id = 3;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_004') WHERE cart_id = 4;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_005') WHERE cart_id = 5;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_006') WHERE cart_id = 6;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_007') WHERE cart_id = 7;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_008') WHERE cart_id = 8;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_009') WHERE cart_id = 9;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_010') WHERE cart_id = 10;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_011') WHERE cart_id = 11;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_012') WHERE cart_id = 12;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_013') WHERE cart_id = 13;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_014') WHERE cart_id = 14;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_015') WHERE cart_id = 15;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_016') WHERE cart_id = 16;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_017') WHERE cart_id = 17;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_018') WHERE cart_id = 18;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_019') WHERE cart_id = 19;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_020') WHERE cart_id = 20;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_021') WHERE cart_id = 21;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_022') WHERE cart_id = 22;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_023') WHERE cart_id = 23;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_024') WHERE cart_id = 24;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_025') WHERE cart_id = 25;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_026') WHERE cart_id = 26;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_027') WHERE cart_id = 27;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_028') WHERE cart_id = 28;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_029') WHERE cart_id = 29;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_030') WHERE cart_id = 30;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_031') WHERE cart_id = 31;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_032') WHERE cart_id = 32;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_033') WHERE cart_id = 33;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_034') WHERE cart_id = 34;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_035') WHERE cart_id = 35;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_036') WHERE cart_id = 36;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_037') WHERE cart_id = 37;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_038') WHERE cart_id = 38;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_039') WHERE cart_id = 39;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_040') WHERE cart_id = 40;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_041') WHERE cart_id = 41;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_042') WHERE cart_id = 42;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_043') WHERE cart_id = 43;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_044') WHERE cart_id = 44;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_045') WHERE cart_id = 45;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_046') WHERE cart_id = 46;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_047') WHERE cart_id = 47;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_048') WHERE cart_id = 48;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_049') WHERE cart_id = 49;
UPDATE carts SET home_zone_id = (SELECT zone_id FROM map_zones WHERE name = 'ChargingZone_050') WHERE cart_id = 50;