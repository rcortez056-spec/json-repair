FROM apify/actor-python:3.13

COPY requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt

COPY . ./
RUN python3 -m compileall -q src/

CMD ["python3", "-m", "src"]
