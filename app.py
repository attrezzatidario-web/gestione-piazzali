{% extends "layout.html" %}
{% set title = "Dashboard" %}
{% block content %}
  <div class="d-flex flex-wrap align-items-end justify-content-between gap-3 mb-3">
    <div>
      <h1 class="h4 mb-1">Dashboard</h1>
      <div class="text-muted">Scegli <strong>anno → mese → piazzale</strong> per vedere gli articoli richiesti.</div>
    </div>
    <div>
      <a class="btn btn-outline-secondary" href="{{ url_for('upload') }}">+ Nuovo upload</a>
    </div>
  </div>

  <form class="card shadow-sm mb-3" method="get" action="{{ url_for('dashboard') }}">
    <div class="card-body">
      <div class="row g-3">
        <div class="col-md-3">
          <label class="form-label">Anno</label>
          <select class="form-select" name="year" onchange="this.form.submit()">
            {% for y in years %}
              <option value="{{ y }}" {% if selected_year==y %}selected{% endif %}>{{ y }}</option>
            {% endfor %}
          </select>
        </div>

        <div class="col-md-3">
          <label class="form-label">Mese</label>
          <select class="form-select" name="month" onchange="this.form.submit()">
            {% for m in months %}
              <option value="{{ m }}" {% if selected_month==m %}selected{% endif %}>{{ m }}</option>
            {% endfor %}
          </select>
        </div>

        <div class="col-md-6">
          <label class="form-label">Piazzale</label>
          <select class="form-select" name="piazzale" onchange="this.form.submit()">
            {% for p in piazzali %}
              <option value="{{ p }}" {% if selected_piazzale==p %}selected{% endif %}>{{ p }}</option>
            {% endfor %}
          </select>
        </div>
      </div>
    </div>
  </form>

  <div class="card shadow-sm">
    <div class="card-body">
      <div class="d-flex justify-content-between align-items-center flex-wrap gap-2 mb-3">
        <div>
          <div class="fw-semibold">Risultati</div>
          <div class="text-muted small">
            {% if selected_year and selected_month and selected_piazzale %}
              {{ selected_year }} • {{ selected_month }} • {{ selected_piazzale }}
            {% else %}
              Nessun dato (carica un file).
            {% endif %}
          </div>
        </div>

        {% if selected_year and selected_month and selected_piazzale %}
          <a class="btn btn-sm btn-outline-primary"
             href="{{ url_for('export_csv', year=selected_year, month=selected_month, piazzale=selected_piazzale) }}">
            Esporta CSV
          </a>
        {% endif %}
      </div>

      <div class="table-responsive">
        <table class="table table-sm table-striped align-middle">
          <thead>
            <tr>
              <th style="width: 110px;">Numero</th>
              <th>Articolo</th>
              <th style="width: 190px;" class="text-end">Quantità richiesta</th>
            </tr>
          </thead>
          <tbody>
            {% for r in data %}
              <tr>
                <td>{{ r["numero"] if r["numero"] is not none else "" }}</td>
                <td>{{ r["articolo"] or "" }}</td>
                <td class="text-end">{{ r["quantita_richiesta"] if r["quantita_richiesta"] is not none else "" }}</td>
              </tr>
            {% endfor %}
            {% if not data %}
              <tr><td colspan="3" class="text-muted">Nessun dato per la selezione corrente.</td></tr>
            {% endif %}
          </tbody>
        </table>
      </div>
    </div>
  </div>
{% endblock %}
