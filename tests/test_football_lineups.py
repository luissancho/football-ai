from mtpy.models import football as models


def test_players_keep_the_wordpress_id_as_their_last_column(fresh_app):
    """`players` lleva `wp_id` entero, opcional y al final, como lo deja el `ALTER TABLE` de la puesta en marcha."""
    from mtpy.core.dal.PostgreSQL import PostgreSQL
    from tests.conftest import RecordingAdapter

    fresh_app.set('db', RecordingAdapter())
    model = models.Players()
    assert model.columns[-1] == 'wp_id'
    fresh_app.db.data_types = PostgreSQL.data_types
    assert '"wp_id" INTEGER NULL' in fresh_app.db.build_create_query(model.table, model.meta, key=model.key)


def test_veo_models_copy_the_shape_of_instat_models(fresh_app):
    """`veo_models` tiene las columnas, la clave y el orden de `instat_models` en su propia tabla."""
    veo, instat = models.VeoModels(), models.InstatModels()
    assert veo.table == 'football.veo_models'
    assert (veo.columns, veo.key, veo.sort) == (instat.columns, instat.key, instat.sort)
