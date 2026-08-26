-- ============================================================
-- SCHEMA MYSQL - PROJET IMMOBILIER
-- Compatible Django (sans migrations)
-- ============================================================

CREATE DATABASE IF NOT EXISTS immo_db
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

USE immo_db;

-- ------------------------------------------------------------
-- USER (table native Django auth)
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS auth_user (
  id            INT AUTO_INCREMENT PRIMARY KEY,
  username      VARCHAR(150)  NOT NULL UNIQUE,
  email         VARCHAR(254)  NOT NULL,
  password      VARCHAR(128)  NOT NULL,
  first_name    VARCHAR(150)  NOT NULL DEFAULT '',
  last_name     VARCHAR(150)  NOT NULL DEFAULT '',
  is_active     TINYINT(1)    NOT NULL DEFAULT 1,
  is_staff      TINYINT(1)    NOT NULL DEFAULT 0,
  is_superuser  TINYINT(1)    NOT NULL DEFAULT 0,
  date_joined   DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
  last_login    DATETIME      NULL
);

-- ------------------------------------------------------------
-- PROFIL
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS immo_profil (
  id          INT AUTO_INCREMENT PRIMARY KEY,
  user_id     INT          NOT NULL UNIQUE,
  role        VARCHAR(20)  NOT NULL,
  telephone   VARCHAR(20)  NULL,
  CONSTRAINT fk_profil_user
    FOREIGN KEY (user_id) REFERENCES auth_user(id)
    ON DELETE CASCADE,
  CONSTRAINT chk_profil_role
    CHECK (role IN ('client','agent','manager','bailleur'))
);

-- ------------------------------------------------------------
-- CATEGORIE
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS immo_categorie (
  id              INT AUTO_INCREMENT PRIMARY KEY,
  type_categorie  VARCHAR(100) NOT NULL
);

-- ------------------------------------------------------------
-- PROPRIETE
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS immo_propriete (
  id            INT AUTO_INCREMENT PRIMARY KEY,
  type_bien     VARCHAR(50)   NOT NULL,
  option        VARCHAR(10)   NOT NULL,
  adresse       VARCHAR(255)  NOT NULL,
  surface       DOUBLE        NOT NULL,
  nombre_piece  INT           NOT NULL,
  annee         INT           NOT NULL,
  prix          INT           NOT NULL,
  categorie_id  INT           NOT NULL,
  bailleur_id   INT           NOT NULL,
  agent_id      INT           NULL,
  statut        VARCHAR(20)   NOT NULL DEFAULT 'en_attente',
  image         VARCHAR(255)  NULL,
  date_creation DATETIME      NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_prop_categorie
    FOREIGN KEY (categorie_id) REFERENCES immo_categorie(id)
    ON DELETE CASCADE,
  CONSTRAINT fk_prop_bailleur
    FOREIGN KEY (bailleur_id) REFERENCES auth_user(id)
    ON DELETE CASCADE,
  CONSTRAINT fk_prop_agent
    FOREIGN KEY (agent_id) REFERENCES auth_user(id)
    ON DELETE SET NULL,
  CONSTRAINT chk_prop_type
    CHECK (type_bien IN ('villa','appartement','terrain','bureau')),
  CONSTRAINT chk_prop_option
    CHECK (option IN ('vente','location')),
  CONSTRAINT chk_prop_statut
    CHECK (statut IN ('en_attente','publiee','retiree'))
);

-- ------------------------------------------------------------
-- FAVORI
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS immo_favori (
  id           INT AUTO_INCREMENT PRIMARY KEY,
  client_id    INT      NOT NULL,
  propriete_id INT      NOT NULL,
  date_ajout   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT uq_favori UNIQUE (client_id, propriete_id),
  CONSTRAINT fk_favori_client
    FOREIGN KEY (client_id) REFERENCES auth_user(id)
    ON DELETE CASCADE,
  CONSTRAINT fk_favori_propriete
    FOREIGN KEY (propriete_id) REFERENCES immo_propriete(id)
    ON DELETE CASCADE
);

-- ------------------------------------------------------------
-- RENDEZVOUS
-- ------------------------------------------------------------
CREATE TABLE IF NOT EXISTS immo_rendezvous (
  id           INT AUTO_INCREMENT PRIMARY KEY,
  client_id    INT          NOT NULL,
  propriete_id INT          NOT NULL,
  lieu         VARCHAR(255) NOT NULL,
  adresse      VARCHAR(255) NOT NULL,
  date         DATE         NOT NULL,
  heure        TIME         NOT NULL,
  statut       VARCHAR(20)  NOT NULL DEFAULT 'en_attente',
  date_demande DATETIME     NOT NULL DEFAULT CURRENT_TIMESTAMP,
  CONSTRAINT fk_rdv_client
    FOREIGN KEY (client_id) REFERENCES auth_user(id)
    ON DELETE CASCADE,
  CONSTRAINT fk_rdv_propriete
    FOREIGN KEY (propriete_id) REFERENCES immo_propriete(id)
    ON DELETE CASCADE,
  CONSTRAINT chk_rdv_statut
    CHECK (statut IN ('en_attente','confirme','annule'))
);

-- ------------------------------------------------------------
-- INDEX
-- ------------------------------------------------------------
CREATE INDEX idx_propriete_statut    ON immo_propriete(statut);
CREATE INDEX idx_propriete_bailleur  ON immo_propriete(bailleur_id);
CREATE INDEX idx_propriete_agent     ON immo_propriete(agent_id);
CREATE INDEX idx_rdv_client          ON immo_rendezvous(client_id);
CREATE INDEX idx_rdv_statut          ON immo_rendezvous(statut);
CREATE INDEX idx_favori_client       ON immo_favori(client_id);