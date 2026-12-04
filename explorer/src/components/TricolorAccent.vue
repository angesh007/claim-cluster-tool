<template>
  <div class="tricolor-accent" aria-hidden="true">
    <span class="tricolor-accent__saffron"></span>
    <span class="tricolor-accent__white"></span>
    <span class="tricolor-accent__green"></span>
  </div>
</template>

<style>
.tricolor-accent {
  display: flex;
  align-items: center;
  gap: 5px;
  width: max-content;
  margin-bottom: 28px;
}

.tricolor-accent span {
  display: block;
  height: 3px;
  border-radius: 2px;
}

.tricolor-accent__saffron {
  width: 24px;
  background: var(--color-saffron);
}

.tricolor-accent__white {
  width: 12px;
  background: var(--color-white);
  opacity: .8;
}

.tricolor-accent__green {
  width: 6px;
  background: var(--color-india-green);
}
</style>
