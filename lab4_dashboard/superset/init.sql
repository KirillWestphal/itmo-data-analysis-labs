-- Таблицы для дашборда: те же CSV, что готовит lab4_data_prep.ipynb.
CREATE TABLE respondents (
    id int, "алгоритм" text, "сегмент" text, "шум" int,
    "V01 освежить дыхание" int, "V02 уверенность" int, "V03 освежить рот" int,
    "V04 убрать неприятный вкус" int, "V05 замена сладостей" int, "V06 хочется сладкого" int,
    "V07 концентрация" int, "V08 отвлечься и подумать" int, "V09 боль в горле" int,
    "V10 заложенность носа" int, "V11 самочувствие" int,
    "ГК1" double precision, "ГК2" double precision, "ГК3" double precision
);
CREATE TABLE features_long (id int, "алгоритм" text, "сегмент" text, "шум" int,
                            "признак" text, "значение" int);
CREATE TABLE answers (id int, "признак" text, "значение" int);
CREATE TABLE metrics ("алгоритм" text, "параметры" text, "кластеров" int,
                      "доля шума проц" double precision, "силуэт" double precision,
                      "Дэвис-Болдин" double precision, "Калински-Харабаш" double precision);
CREATE TABLE param_search ("алгоритм" text, "параметр" text, "значение" double precision,
                           "кластеров" int, "доля шума проц" double precision,
                           "силуэт" double precision, "Дэвис-Болдин" double precision);
COPY respondents FROM '/data/respondents.csv' WITH (FORMAT csv, HEADER true);
COPY features_long FROM '/data/features_long.csv' WITH (FORMAT csv, HEADER true);
COPY answers FROM '/data/answers.csv' WITH (FORMAT csv, HEADER true);
COPY metrics FROM '/data/metrics.csv' WITH (FORMAT csv, HEADER true);
COPY param_search FROM '/data/param_search.csv' WITH (FORMAT csv, HEADER true);
