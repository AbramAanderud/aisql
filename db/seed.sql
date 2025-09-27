DROP TABLE IF EXISTS Ban;
DROP TABLE IF EXISTS MatchParticipants;
DROP TABLE IF EXISTS "Match";
DROP TABLE IF EXISTS Player;
DROP TABLE IF EXISTS Champion;
DROP TABLE IF EXISTS Team;

CREATE TABLE Team (
  team_id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  region TEXT NOT NULL
);

CREATE TABLE Player (
  player_id INTEGER PRIMARY KEY AUTOINCREMENT,
  summoner_name TEXT NOT NULL,
  role TEXT NOT NULL,
  team_id INTEGER NOT NULL REFERENCES Team(team_id)
);

CREATE TABLE Champion (
  champion_id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  class TEXT
);

CREATE TABLE "Match" (
  match_id INTEGER PRIMARY KEY AUTOINCREMENT,
  match_date TEXT NOT NULL,
  patch TEXT NOT NULL,
  duration_seconds INTEGER NOT NULL,
  blue_team_id INTEGER NOT NULL REFERENCES Team(team_id),
  red_team_id  INTEGER NOT NULL REFERENCES Team(team_id),
  winner_team_id INTEGER NOT NULL REFERENCES Team(team_id)
);

CREATE TABLE MatchParticipants (
  participant_id INTEGER PRIMARY KEY AUTOINCREMENT,
  match_id INTEGER NOT NULL REFERENCES "Match"(match_id),
  player_id INTEGER NOT NULL REFERENCES Player(player_id),
  team_id INTEGER NOT NULL REFERENCES Team(team_id),
  champion_id INTEGER NOT NULL REFERENCES Champion(champion_id),
  role TEXT NOT NULL,
  lane TEXT,
  kills INTEGER NOT NULL DEFAULT 0,
  deaths INTEGER NOT NULL DEFAULT 0,
  assists INTEGER NOT NULL DEFAULT 0,
  gold INTEGER NOT NULL DEFAULT 0,
  cs INTEGER NOT NULL DEFAULT 0,
  dmg INTEGER NOT NULL DEFAULT 0,
  vision INTEGER NOT NULL DEFAULT 0,
  win INTEGER NOT NULL            -- 1/0
);

CREATE TABLE Ban (
  ban_id INTEGER PRIMARY KEY AUTOINCREMENT,
  match_id INTEGER NOT NULL REFERENCES "Match"(match_id),
  team_id INTEGER NOT NULL REFERENCES Team(team_id),
  champion_id INTEGER NOT NULL REFERENCES Champion(champion_id),
  phase INTEGER NOT NULL,
  pick_order INTEGER NOT NULL,
  side TEXT NOT NULL
);

INSERT INTO Team(name,region) VALUES ('Cloud Drake Crew','NA'),('Baron Hunters','NA');

INSERT INTO Player(summoner_name,role,team_id) VALUES
 ('TopCat','TOP',1),('JungleJam','JUNGLE',1),('MidMage','MID',1),
 ('SharpShooter','ADC',1),('WardLord','SUPPORT',1),
 ('RockTop','TOP',2),('SmiteKing','JUNGLE',2),('ArcMid','MID',2),
 ('CritCarry','ADC',2),('LampPost','SUPPORT',2);

INSERT INTO Champion(name,class) VALUES
 ('Aatrox','Fighter'),('Lee Sin','Assassin'),('Orianna','Mage'),
 ('Jinx','Marksman'),('Thresh','Support');

INSERT INTO "Match"(match_date,patch,duration_seconds,blue_team_id,red_team_id,winner_team_id)
VALUES ('2025-09-20T20:15:00','14.18',1985,1,2,1);

INSERT INTO MatchParticipants(match_id,player_id,team_id,champion_id,role,lane,kills,deaths,assists,gold,cs,dmg,vision,win) VALUES
 (1,1,1,1,'TOP','TOP',5,2,6,12000,230,18000,20,1),
 (1,2,1,2,'JUNGLE','JUNGLE',3,4,10,11000,180,15000,45,1),
 (1,3,1,3,'MID','MID',7,1,5,13000,250,22000,15,1),
 (1,4,1,4,'ADC','BOT',8,2,7,14000,300,26000,10,1),
 (1,5,1,5,'SUPPORT','SUPPORT',1,3,14,9000,30,5000,70,1),
 (1,6,2,1,'TOP','TOP',2,6,4,10000,210,15000,18,0),
 (1,7,2,2,'JUNGLE','JUNGLE',4,5,6,10500,170,14000,38,0),
 (1,8,2,3,'MID','MID',3,7,3,11500,220,17000,12,0),
 (1,9,2,4,'ADC','BOT',5,5,4,12000,280,21000,9,0),
 (1,10,2,5,'SUPPORT','SUPPORT',0,6,9,8500,25,4000,62,0);

INSERT INTO Ban(match_id,team_id,champion_id,phase,pick_order,side) VALUES
 (1,1,1,1,1,'BLUE'),(1,2,3,1,2,'RED'),(1,1,2,1,3,'BLUE'),(1,2,4,1,4,'RED');
