from hashlib import sha256
import json
from math import ceil, floor

import numpy as np
from sklearn.linear_model import QuantileRegressor
from sklearn.metrics import mean_pinball_loss
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from domain.shop_history import work_orders

QUANTILES = (0.2, 0.8)
SPLIT = 110

def _sample():
    records = list(work_orders())
    x = np.array([row[:4] for row in records], dtype=float)
    y = np.array([row[4] for row in records], dtype=float)
    return records,x,y

def _fit(x,y):
    return [make_pipeline(StandardScaler(), QuantileRegressor(quantile=q,alpha=0.02,solver='highs')).fit(x[:SPLIT],y[:SPLIT])
            for q in QUANTILES]

def _bounds(models,vector):
    point = sorted(float(model.predict(vector)[0]) for model in models)
    return max(1,floor(point[0])),max(1,ceil(point[1]))

def calculate(data):
    records,x,y = _sample()
    future = np.array([[data['minutes'],data['mass'],data['stones'],data['backlog']]],dtype=float)
    models = _fit(x,y)
    held = np.vstack([model.predict(x[SPLIT:]) for model in models])
    lower,upper = np.min(held,axis=0),np.max(held,axis=0)
    lower_days,upper_days = _bounds(models,future)
    return {'algorithm':'QuantileRegressor','quantiles':list(QUANTILES),'seed':1088,
            'train_rows':SPLIT,'held_rows':len(y)-SPLIT,'lower_days':lower_days,
            'upper_days':upper_days,
            'coverage':round(float(np.mean((lower<=y[SPLIT:]) & (y[SPLIT:]<=upper))),4),
            'p20_pinball':round(mean_pinball_loss(y[SPLIT:],held[0],alpha=.2),4),
            'p80_pinball':round(mean_pinball_loss(y[SPLIT:],held[1],alpha=.8),4),
            'crossing_rows':int(np.sum(held[0]>held[1])),
            'input_sha256':sha256(json.dumps([records,data],sort_keys=True).encode()).hexdigest()}


def compare_skip_polish(data):
    """Estimate the P80 lead time with and without the polishing operation.

    Both variants are scored by the same fitted quantile models, trained on the
    same sample batch, and use the same backlog count. Only the operation
    minutes differ, so the two upper limits stay directly comparable.
    """
    records,x,y = _sample()
    models = _fit(x,y)
    held = np.vstack([model.predict(x[SPLIT:]) for model in models])
    lower,upper = np.min(held,axis=0),np.max(held,axis=0)
    keep_minutes = int(data['minutes'])
    skip_minutes = keep_minutes - int(data['polish_minutes'])
    if skip_minutes <= 0:
        raise ValueError('省去抛光后没有剩余的工台分钟')
    keep_vector = np.array([[keep_minutes,data['mass'],data['stones'],data['backlog']]],dtype=float)
    skip_vector = np.array([[skip_minutes,data['mass'],data['stones'],data['backlog']]],dtype=float)
    keep_lower,keep_upper = _bounds(models,keep_vector)
    skip_lower,skip_upper = _bounds(models,skip_vector)
    return {'algorithm':'QuantileRegressor','quantiles':list(QUANTILES),'seed':1088,
            'train_rows':SPLIT,'held_rows':len(y)-SPLIT,
            'keep_minutes':keep_minutes,'skip_minutes':skip_minutes,'polish_minutes':int(data['polish_minutes']),
            'backlog':int(data['backlog']),
            'keep_lower_days':keep_lower,'keep_upper_days':keep_upper,
            'skip_lower_days':skip_lower,'skip_upper_days':skip_upper,
            'earlier_days':keep_upper-skip_upper,
            'coverage':round(float(np.mean((lower<=y[SPLIT:]) & (y[SPLIT:]<=upper))),4),
            'p20_pinball':round(mean_pinball_loss(y[SPLIT:],held[0],alpha=.2),4),
            'p80_pinball':round(mean_pinball_loss(y[SPLIT:],held[1],alpha=.8),4),
            'crossing_rows':int(np.sum(held[0]>held[1])),
            'input_sha256':sha256(json.dumps([records,data],sort_keys=True).encode()).hexdigest()}
