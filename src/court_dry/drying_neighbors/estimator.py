def train_core(x, y):
    from sklearn.neighbors import KNeighborsRegressor
    return KNeighborsRegressor(n_neighbors=7, weights='distance', p=1).fit(x, y)

def model_value(model, x, ref):
    return model.predict(x)[0]
