# Describing an Ontology Using Triples
Source: [URL_REDACTED]
From: "A Practical Guide to Using Data Ontologies" (DHI, Arts, Humanities and Social Sciences)

## 4.2. Describing an ontology using triples

A **triple** is a way of codifying data using the simple structure **subject-predicate-object**.
Also called a *semantic triple* or *RDF triple*.

Examples:
- Waterstones -> sells -> books
- Sarah -> lives in -> Hull

### Use triples when defining the ontology

**Attributes of individual entities:**
- shop -> hasType -> type
- shop -> hasName -> name  
- book -> hasAuthor -> name

**Relationships between entities:**
- shop -> hasStock -> book
- shop -> hasCustomer -> person
- book -> hasBuyer -> person

**Bi-directional relationships:**
- book -> isStockedBy -> shop
- person -> isCustomerOf -> shop
- person -> isBuyerOf -> book

### Use triples when applying the ontology to data

When the ontology is applied to actual data, the data is also described as triples:
- shop -> hasName -> Waterstones
- shop -> hasName -> Foyle's
- shop -> hasName -> Biff's Books

Applied to real data:
- shop -> hasType -> books
- shop -> hasName -> Waterstones
- shop -> hasStock -> book
- book -> hasTitle -> War and Peace
- book -> hasAuthor -> Leo Tolstoy
- book -> hasBuyer -> person
- shop -> hasCustomer -> person
- person -> hasName -> Rachel

The subject is always an entity (shop, book, person), and the object is either another entity or an attribute of the subject. The predicate (hasName, hasCustomer, etc.) describes the relationship between the two.

When the object is an attribute, its value might be unique (e.g., Rachel) or restricted to a defined taxonomy (e.g., type of shop: books, groceries, hardware).

Triples describing relationships between entities rely on attributes to make clear WHICH specific entity is being related:

shop {
  hasType -> books
  hasName -> Waterstones
}
hasStock ->
book {
  hasTitle -> War and Peace
  hasAuthor -> Leo Tolstoy
}

### Design decisions
The author's name could be expressed as an attribute (book -> hasAuthor -> Leo Tolstoy) OR as a relationship to another entity (book -> hasAuthor -> person, person -> hasName -> Leo Tolstoy). These are design decisions determined by the scope and purpose of your ontology.

**The basic grammar of a triple enables us to describe anything in the world.**
